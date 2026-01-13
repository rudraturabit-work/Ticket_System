import mysql.connector
from flask import Blueprint, jsonify, request, session, current_app
from flask_pydantic import validate
from werkzeug.security import generate_password_hash, check_password_hash

from Ticketing_System.Ticket_System.backend.config.database import get_db
from Ticketing_System.Ticket_System.backend.config.reddis_client import cache_redis
from Ticketing_System.Ticket_System.backend.utils.decorators import login_required
from Ticketing_System.Ticket_System.backend.schemas.auth_schemas import (
    RegisterValidation,
    LoginValidation,
    TicketValidation,
    TriggerTicketUpdateValidation,
    TicketStatusUpdateValidation,
    AdminTicketUpdateValidation,
    TriageTicketCreateValidation
)

auth_bp = Blueprint("auth", __name__)


# ==================================================
# AUTH
# ==================================================

@auth_bp.route("/login", methods=["POST"])
@validate()
def login(body: LoginValidation):
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT CustomerID  AS user_id, role, password ,  is_triage , dept_id FROM customers WHERE email=%s",
            (body.email,)
        )
        user = cursor.fetchone()

        if not user or not check_password_hash(user["password"], body.password):
            return jsonify({"error": "Invalid credentials"}), 401

        session["user_id"] = user["user_id"]
        session["role"] = user["role"]
        session["is_triage"] = user["is_triage"]
        session["dept_id"] = user["dept_id"]
        user.pop("password")
        return jsonify({
    "user_id": user["user_id"],
    "role": user["role"],
    "dept_id": user["dept_id"],
    "is_triage": bool(user["is_triage"]),
    "email": body.email
}), 200


    except mysql.connector.Error as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cursor.close()
        db.close()


@auth_bp.route("/register", methods=["POST"])
@validate()
def register(body: RegisterValidation):
    if body.password != body.confirm_password:
        return jsonify({"error": "Passwords do not match"}), 400
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO customers (name, email, password, role)
            VALUES (%s, %s, %s, 'Customer')
            """,
            (
                body.username,
                body.email,
                generate_password_hash(body.password),
            )
        )
        db.commit()
        return jsonify({"message": "Registered"}), 201

    except mysql.connector.IntegrityError:
        db.rollback()
        return jsonify({"error": "Email already exists"}), 409
    except mysql.connector.Error as e:
        db.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cursor.close()
        db.close()


# ==================================================
# CUSTOMER TICKETS
# ==================================================

@auth_bp.route("/ticket", methods=["POST"])
@login_required
@validate()
def create_ticket(body: TicketValidation):
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        customer_id = session["user_id"]

        # 🔑 If agent/admin is creating ticket for someone else
        if session["role"] in ("Agent", "Admin") and body.customer_email:
            cursor.execute(
                "SELECT CustomerID FROM customers WHERE email=%s",
                (body.customer_email,)
            )
            user = cursor.fetchone()
            if not user:
                return jsonify({"error": "Customer not found"}), 404

            customer_id = user["CustomerID"]

        cursor.execute(
            """
            INSERT INTO tickets (
                customer_id, subject, description, priority, status
            )
            VALUES (%s, %s, %s, %s, 'OPEN')
            """,
            (
                customer_id,
                body.title,
                body.description,
                body.priority.value
            )
        )

        db.commit()
        return jsonify({"message": "Ticket created"}), 201

    except mysql.connector.Error as e:
        db.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cursor.close()
        db.close()


@auth_bp.route("/ticket/update", methods=["POST"])
@login_required
@validate()
def update_my_ticket(body: TicketValidation):
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            """
            UPDATE tickets
            SET subject=%s, description=%s, priority=%s
            WHERE ticket_id=%s AND CustomerID=%s
            """,
            (
                body.title,
                body.description,
                body.priority.value,
                body.ticket_id,
                session["user_id"],
            )
        )

        if cursor.rowcount == 0:
            return jsonify({"error": "Unauthorized"}), 403

        db.commit()
        return jsonify({"message": "Updated"}), 200

    except mysql.connector.Error as e:
        db.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cursor.close()
        db.close()


@auth_bp.route("/tickets/me", methods=["GET"])
@login_required
def get_my_tickets():
    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            """
            SELECT
                t.ticket_id,
                t.subject,
                t.description,
                t.priority,
                t.status,
                t.created_at,
                d.dept_name,
                a.name AS agent_name
            FROM tickets t
            LEFT JOIN departments d ON t.dept_id = d.dept_id
            LEFT JOIN customers a ON t.assigned_agent_id = a.CustomerID
            WHERE t.customer_id = %s
            ORDER BY t.created_at DESC
            """,
            (session["user_id"],)
        )
        columns = [col[0] for col in cursor.description]
        rows = cursor.fetchall()

        data = [dict(zip(columns, row)) for row in rows]
        return jsonify(data), 200

    except Exception as e:
        current_app.logger.exception(e)
        return jsonify({"debug_error": str(e)}), 500
    finally:
        cursor.close()
        db.close()


# ==================================================
# AGENT / ADMIN ACTIONS
# ==================================================

@auth_bp.route("/ticket/triage", methods=["POST"])
@login_required
@validate()
def triage_ticket(body: TriggerTicketUpdateValidation):
    if session.get("role") not in ("Agent", "Admin"):
        return jsonify({"error": "Forbidden"}), 403
    db = get_db()
    cursor = db.cursor()
    try:

        cursor.execute(
            "SELECT role FROM customers WHERE CustomerID=%s",
            (body.assigned_agent_id,)
        )
        agent = cursor.fetchone()

        if not agent or agent[0] != "Agent":
            return jsonify({
                "error": "Invalid agent",
                "description": "Selected user is not an agent"
            }), 400

        cursor.execute(
            """
            UPDATE customers
            SET dept_id = %s
            WHERE CustomerID = %s AND dept_id IS NULL
            """,
            (body.dept_id, body.assigned_agent_id)
        )

        cursor.execute(
            """
            UPDATE tickets
            SET
                priority = %s,
                dept_id = %s,
                assigned_agent_id = %s,
                status = 'IN_PROGRESS'
            WHERE ticket_id = %s
            """,
            (
                body.priority.value,
                body.dept_id,
                body.assigned_agent_id,
                body.ticket_id
            )
        )

        if cursor.rowcount == 0:
            return jsonify({"error": "Ticket not found"}), 404

        db.commit()
        return jsonify({"message": "Ticket triaged successfully"}), 200

    except Exception as e:
        db.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cursor.close()
        db.close()


@auth_bp.route("/ticket/status", methods=["POST"])
@login_required
@validate()
def update_ticket_status(body: TicketStatusUpdateValidation):
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT assigned_agent_id FROM tickets WHERE ticket_id=%s",
            (body.ticket_id,)
        )
        ticket = cursor.fetchone()

        if not ticket:
            return jsonify({"error": "Ticket not found"}), 404

        if session["role"] == "Agent" and ticket["assigned_agent_id"] != session["user_id"]:
            return jsonify({"error": "Forbidden"}), 403

        cursor.execute(
            "UPDATE tickets SET status=%s WHERE ticket_id=%s",
            (body.status.value, body.ticket_id)
        )

        db.commit()
        return jsonify({"message": "Status updated"}), 200

    except mysql.connector.Error as e:
        db.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cursor.close()
        db.close()


@auth_bp.route("/admin/ticket/update", methods=["POST"])
@login_required
@validate()
def admin_update_ticket(body: AdminTicketUpdateValidation):
    if session.get("role") != "Admin":
        return jsonify({"error": "Forbidden"}), 403
    db = get_db()
    cursor = db.cursor()
    try:
        updates, values = [], []

        if body.priority:
            updates.append("priority=%s")
            values.append(body.priority.value)

        if body.status:
            updates.append("status=%s")
            values.append(body.status.value)

        if body.dept_id:
            cursor.execute("SELECT 1 FROM departments WHERE dept_id=%s", (body.dept_id,))
            if not cursor.fetchone():
                return jsonify({"error": "Invalid department"}), 400
            updates.append("dept_id=%s")
            values.append(body.dept_id)

        if body.assigned_agent_id:
            cursor.execute(
                "SELECT 1 FROM customers WHERE CustomerID=%s AND role='Agent'",
                (body.assigned_agent_id,)
            )
            if not cursor.fetchone():
                return jsonify({"error": "Invalid agent"}), 400
            updates.append("assigned_agent_id=%s")
            values.append(body.assigned_agent_id)

        if not updates:
            return jsonify({"error": "No updates provided"}), 400

        values.append(body.ticket_id)

        cursor.execute(
            f"UPDATE tickets SET {', '.join(updates)} WHERE ticket_id=%s",
            tuple(values)
        )

        if cursor.rowcount == 0:
            return jsonify({"error": "Ticket not found"}), 404

        db.commit()
        return jsonify({"message": "Ticket updated"}), 200

    except Exception as e:
        db.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cursor.close()
        db.close()

# ==================================================
# TICKET VIEWS
# ==================================================
@auth_bp.route("/agent/ticket/update", methods=["POST"])
@login_required
@validate()
def agent_update_ticket(body: AdminTicketUpdateValidation):
    if session.get("role") != "Agent":
        return jsonify({"error": "Forbidden"}), 403
    db = get_db()
    cursor = db.cursor()
    try:
        updates, values = [], []

        if body.priority:
            updates.append("priority=%s")
            values.append(body.priority.value)

        if body.status:
            updates.append("status=%s")
            values.append(body.status.value)

        if body.dept_id:
            cursor.execute("SELECT 1 FROM departments WHERE dept_id=%s", (body.dept_id,))
            if not cursor.fetchone():
                return jsonify({"error": "Invalid department"}), 400
            updates.append("dept_id=%s")
            values.append(body.dept_id)

        if body.assigned_agent_id:
            cursor.execute(
                "SELECT 1 FROM customers WHERE CustomerID=%s AND role='Agent'",
                (body.assigned_agent_id,)
            )
            if not cursor.fetchone():
                return jsonify({"error": "Invalid agent"}), 400
            updates.append("assigned_agent_id=%s")
            values.append(body.assigned_agent_id)

        if not updates:
            return jsonify({"error": "No updates provided"}), 400

        values.append(body.ticket_id)

        cursor.execute(
            f"UPDATE tickets SET {', '.join(updates)} WHERE ticket_id=%s",
            tuple(values)
        )

        if cursor.rowcount == 0:
            return jsonify({"error": "Ticket not found"}), 404

        db.commit()
        return jsonify({"message": "Ticket updated"}), 200

    except Exception as e:
        db.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        cursor.close()
        db.close()


@auth_bp.route("/tickets/all", methods=["GET"])
@login_required
def get_all_tickets():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT
                t.ticket_id,
                t.subject,
                t.description,
                t.priority,
                t.status,
                t.created_at,

                c.Email AS customer_email,

                a.Name AS agent_name,
                d.dept_name

            FROM tickets t
            JOIN customers c ON t.customer_id = c.CustomerID
            LEFT JOIN customers a ON t.assigned_agent_id = a.CustomerID
            LEFT JOIN departments d ON t.dept_id = d.dept_id

            ORDER BY t.created_at DESC
            """
        )
        return jsonify(cursor.fetchall()), 200
    finally:
        cursor.close()
        db.close()


@auth_bp.route("/tickets/assigned/me", methods=["GET"])
@login_required
def get_assigned_tickets():
    if session.get("role") != "Agent":
        return jsonify({"error": "Forbidden"}), 403

    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT
                t.ticket_id,
                t.subject,
                t.description,
                t.priority,
                t.status,
                t.created_at,
                c.Email AS customer_email
            FROM tickets t
            JOIN customers c ON t.customer_id = c.CustomerID
            WHERE t.assigned_agent_id = %s
            ORDER BY t.created_at DESC
            """,
            (session["user_id"],)
        )
        return jsonify(cursor.fetchall()), 200

    finally:
        cursor.close()
        db.close()



@auth_bp.route("/tickets/search", methods=["GET"])
@login_required
def search_tickets():
    if session.get("role") not in ("Agent", "Admin"):
        return jsonify({"error": "Forbidden"}), 403

    email = request.args.get("email")
    if not email:
        return jsonify({"error": "Email required"}), 400
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT
                t.ticket_id,
                t.subject,
                t.priority,
                t.status,
                t.created_at,
                c.email AS customer_email
            FROM tickets t
            JOIN customers c ON t.customer_id = c.CustomerID
            WHERE c.email LIKE %s
            ORDER BY t.created_at DESC
            """,
            (f"%{email}%",)
        )
        return jsonify(cursor.fetchall()), 200
    finally:
        cursor.close()
        db.close()


@auth_bp.route("/departments", methods=["GET"])
@login_required
def get_departments():
    cache_key = "departments:list"



    cached = cache_redis.get(cache_key)
    if cached:
        return jsonify(json.loads(cached)), 20
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT dept_id, dept_name
            FROM departments
            ORDER BY dept_name
        """)
        return jsonify(cursor.fetchall()), 200
    finally:
        cursor.close()


@auth_bp.route("/agents", methods=["GET"])
@login_required
def get_agents():
    dept_id = request.args.get("dept_id")

    # 🔐 Only triage or admin
    if session.get("role") not in ("Admin", "Agent") or (
            session.get("role") == "Agent" and not session.get("is_triage")
    ):
        return jsonify({"error": "Forbidden"}), 403

    cache_key = f"agents:dept:{dept_id or 'all'}"

    cached = cache_redis.get(cache_key)
    if cached:
        return jsonify(json.loads(cached)), 200
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT
                CustomerID,
                Name,
                Email,
                dept_id
            FROM customers
            WHERE role = 'Agent'
            ORDER BY Name
        """)
        return jsonify(cursor.fetchall()), 200
    finally:
        cursor.close()
        db.close()


@auth_bp.route("/tickets/unassigned", methods=["GET"])
@login_required
def get_unassigned_tickets():
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT
                t.ticket_id,
                t.subject,
                t.description,
                t.priority,
                t.status,
                t.created_at,
                c.Email AS customer_email
            FROM tickets t
            JOIN customers c ON t.customer_id = c.CustomerID
            WHERE t.assigned_agent_id IS NULL
              AND t.status = 'OPEN'
            ORDER BY t.created_at ASC
            """
        )
        return jsonify(cursor.fetchall()), 200
    finally:
        cursor.close()
        db.close()
import json
@auth_bp.route("/customers", methods=["GET"])
@login_required
def list_customers():
    if session.get("role") not in ("Agent", "Admin") or (
        session.get("role") == "Agent" and not session.get("is_triage")
    ):
        return jsonify({"error": "Forbidden"}), 403
    cache_key = "customers:list"

    cached = cache_redis.get(cache_key)
    if cached:
        return jsonify(json.loads(cached)), 200
    db = get_db()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT
                CustomerID,
                Name,
                Email
            FROM customers
            WHERE role = 'Customer'
            ORDER BY Name
            """
        )
        return jsonify(cursor.fetchall()), 200
    finally:
        cursor.close()
        db.close()
@auth_bp.route("/ticket/create/triage", methods=["POST"])
@login_required
@validate()
def triage_create_ticket(body: TriageTicketCreateValidation):
    if session.get("role") != "Agent" or not session.get("is_triage"):
        return jsonify({"error": "Forbidden"}), 403

    db = get_db()
    cursor = db.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO tickets (
                customer_id,
                subject,
                description,
                priority,
                status,
                created_at
            )
            VALUES (%s, %s, %s, %s, 'OPEN', NOW())
            """,
            (
                body.customer_id,
                body.subject,
                body.description,
                body.priority.value
            )
        )
        db.commit()
        return jsonify({"message": "Ticket created"}), 201
    except Exception as e:
        db.rollback()
        print("TRIAGE CREATE ERROR:", e)
        return jsonify({"error": str(e)}), 500
    finally:
        cursor.close()
        db.close()

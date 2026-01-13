import streamlit as st
import requests
from typing import Dict, Any

BASE_URL = "http://127.0.0.1:5000"

# ============================================================
# PAGE CONFIG & SESSION STATE
# ============================================================
st.set_page_config(page_title="Ticketing System", layout="wide")

if "api" not in st.session_state:
    st.session_state.api = requests.Session()

if "logged_in" not in st.session_state:
    st.session_state.logged_in = False

if "role" not in st.session_state:
    st.session_state.role = None

if "user_id" not in st.session_state:
    st.session_state.user_id = None

if "dept_id" not in st.session_state:
    st.session_state.dept_id = None

if "email" not in st.session_state:
    st.session_state.email = None
if "refresh" not in st.session_state:
    st.session_state.refresh = False
if "triage_form_key" not in st.session_state:
    st.session_state.triage_form_key = "triage_create_ticket"

api = st.session_state.api


def api_get(path: str, params: Dict = None) -> Any:
    """GET request to backend (no cache)"""
    try:
        r = api.get(
            f"{BASE_URL}{path}",
            params=params,
            timeout=5,
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Pragma": "no-cache",
                "Expires": "0",
            }
        )
        r.raise_for_status()
        return r.json()
    except requests.exceptions.RequestException as e:
        st.error(f"API Error: {str(e)}")
        return None


def api_post(path: str, payload: Dict = None) -> Any:
    """POST request to backend"""
    try:
        r = api.post(f"{BASE_URL}{path}", json=payload, timeout=5)
        r.raise_for_status()
        return r.json()
    except requests.exceptions.RequestException as e:
        st.error(f"API Error: {str(e)}")
        return None


def api_put(path: str, payload: Dict = None) -> Any:
    """PUT request to backend"""
    try:
        r = api.put(f"{BASE_URL}{path}", json=payload, timeout=5)
        r.raise_for_status()
        return r.json()
    except requests.exceptions.RequestException as e:
        st.error(f"API Error: {str(e)}")
        return None


def logout():
    """Logout user and clear session"""
    try:
        api_post("/logout", {})
    except Exception:
        pass
    st.session_state.clear()
    st.rerun()


def show_login_register():
    """Display login and register tabs"""
    st.title("🎫 Ticketing System")

    login_tab, register_tab = st.tabs(["Login", "Register"])

    with login_tab:
        st.subheader("Login")
        email = st.text_input("Email", key="login_email")
        password = st.text_input("Password", type="password", key="login_password")

        if st.button("Login", key="login_btn"):
            if not email or not password:
                st.error("Please fill in all fields")
            else:
                response = api_post("/login", {
                    "email": email,
                    "password": password
                })

                if response is None:
                    st.error("Server error. Please try again.")
                    return


                if response.get("error"):
                    st.error(response["error"])
                    return


                required_fields = ["user_id", "role"]
                missing = [f for f in required_fields if not response.get(f)]
                if missing:
                    st.error(f"Login response missing fields: {missing}")
                    return


                required_fields = ["user_id", "role"]
                missing = [f for f in required_fields if not response.get(f)]
                if missing:
                    st.error(f"Login response missing fields: {missing}")
                    st.stop()

                # ✅ Set session state
                st.session_state.logged_in = True
                st.session_state.user_id = response["user_id"]
                st.session_state.email = response.get("email", email)
                st.session_state.role = response["role"]
                st.session_state.dept_id = response.get("dept_id")
                st.session_state.is_triage = bool(response.get("is_triage", False))

                st.success(f"Logged in as {st.session_state.role}")
                st.rerun()

    with register_tab:
        st.subheader("Register")
        username = st.text_input("Username", key="reg_username")
        email = st.text_input("Email", key="reg_email")
        password = st.text_input("Password", type="password", key="reg_password")
        confirm_password = st.text_input("Confirm Password", type="password", key="reg_confirm")

        if st.button("Register", key="register_btn"):
            if not all([username, email, password, confirm_password]):
                st.error("Please fill in all fields")
            elif password != confirm_password:
                st.error("Passwords do not match")
            else:
                response = api_post("/register", {
                    "username": username,
                    "email": email,
                    "password": password,
                    "confirm_password": confirm_password
                })

                if response:
                    st.success("Registered successfully! Please login.")
                else:
                    st.error("Registration failed")


def show_customer_dashboard():
    """Customer role dashboard"""
    st.title("🧑 Customer Dashboard")

    col1, col2 = st.columns([4, 1])
    with col1:
        st.subheader("My Tickets")
    with col2:
        if st.button("Logout", key="logout_btn"):
            logout()

    tickets = api_get("/tickets/me")

    if not tickets:
        st.info("No tickets yet.")
    else:
        for t in tickets:
            with st.expander(
                    f"#{t.get('ticket_id', 'N/A')} — {t.get('subject', 'N/A')} — {t.get('status', 'N/A')}"
            ):
                col1, col2 = st.columns(2)
                with col1:
                    st.write(f"**Priority:** {t.get('priority', 'N/A')}")
                    st.write(f"**Status:** {t.get('status', 'N/A')}")
                with col2:
                    st.write(f"**Created:** {t.get('created_at', 'N/A')}")
                    st.write(f"**Updated:** {t.get('updated_at', 'N/A')}")

                st.write(f"**Description:** {t.get('description', 'N/A')}")

    st.divider()
    st.subheader("➕ Create New Ticket")

    with st.form("create_ticket_customer"):
        title = st.text_input("Title")
        description = st.text_area("Description")
        priority = st.selectbox("Priority", ["LOW", "MEDIUM", "HIGH", "URGENT"])

        if st.form_submit_button("Create Ticket"):
            if not title or not description:
                st.error("Please fill in all fields")
            else:
                response = api_post("/ticket", {
                    "title": title,
                    "description": description,
                    "priority": priority
                })

                if response:
                    st.success("Ticket created successfully!")
                    st.rerun()


def show_local_agent_dashboard():
    # 🔐 Authorization
    if st.session_state.get("role") != "Agent" or not st.session_state.get("is_triage"):
        st.error("Unauthorized")
        st.stop()

    st.title("🧭 Local Agent Dashboard")

    if st.button("Logout"):
        logout()

    # -------------------- LOAD DATA (FIRST) --------------------
    customers = api_get("/customers")
    departments = api_get("/departments") or []
    agents = api_get("/agents") or []
    tickets = api_get("/tickets/unassigned")

    if customers is None:
        st.error("Failed to load customers")
        return

    # -------------------- CUSTOMERS --------------------
    st.subheader("👥 Registered Customers")

    with st.expander("View Customers"):
        for c in customers:
            st.write(f"**{c['Name']}** — {c['Email']}")

    # -------------------- CREATE TICKET --------------------
    st.subheader("➕ Create Ticket for Customer")

    customer_map = {
        f"{c['Name']} ({c['Email']})": c["CustomerID"]
        for c in customers
    }

    with st.form("triage_create_ticket"):
        selected_customer = st.selectbox(
            "Select Customer",
            list(customer_map.keys())
        )
        subject = st.text_input("Subject")
        description = st.text_area("Description")
        priority = st.selectbox(
            "Priority",
            ["LOW", "MEDIUM", "HIGH", "URGENT"]
        )

        if st.form_submit_button("Create Ticket"):
            if not subject or not description:
                st.error("All fields are required")
            else:
                response = api_post(
                    "/ticket/create/triage",
                    {
                        "customer_id": customer_map[selected_customer],
                        "subject": subject,
                        "description": description,
                        "priority": priority
                    }
                )

                if response is None:
                    st.error("Server error. Please try again.")
                elif response.get("error"):
                    st.error(response["error"])
                else:
                    st.success("Ticket created successfully!")
                    st.rerun()

    # -------------------- UNASSIGNED TICKETS --------------------


    if not tickets:
        st.info("No unassigned tickets.")
        return

    dept_map = {d["dept_name"]: d for d in departments}

    for t in tickets:
        with st.expander(f"🎫 #{t['ticket_id']} — {t['subject']}"):
            with st.expander(f"🎫 #{t['ticket_id']} — {t['subject']}"):
                col1, col2 = st.columns(2)

                with col1:
                    st.write("**Customer**")
                    st.write(t.get("customer_email", "N/A"))

                    st.write("**Description**")
                    st.info(t.get("description", "N/A"))

                with col2:
                    st.write("**Current Priority**")
                    st.write(t.get("priority", "N/A"))

                    st.write("**Created At**")
                    st.write(t.get("created_at", "N/A"))

                st.markdown("---")

                with st.form(f"triage_assign_{t['ticket_id']}"):
                    # Department selection
                    dept_name = st.selectbox(
                        "Department",
                        list(dept_map.keys()),
                        key=f"dept_{t['ticket_id']}"
                    )

                    # Filter agents by department
                    dept_agents = [
                        a for a in agents
                        if a.get("dept_id") == dept_map[dept_name]["dept_id"]
                    ]

                    agent_map = {
                        f"{a['Name']} ({a['Email']})": a
                        for a in dept_agents
                    }

                    if not agent_map:
                        st.warning("No agents available for this department.")
                        submitted = st.form_submit_button("Assign Ticket", disabled=True)
                    else:
                        agent_label = st.selectbox(
                            "Assign Agent",
                            list(agent_map.keys())
                        )

                        priority = st.selectbox(
                            "Priority",
                            ["LOW", "MEDIUM", "HIGH", "URGENT"],
                            index=1
                        )

                        submitted = st.form_submit_button("Assign Ticket")

                    if submitted:
                        response = api_post(
                            "/ticket/triage",
                            {
                                "ticket_id": t["ticket_id"],
                                "dept_id": dept_map[dept_name]["dept_id"],
                                "assigned_agent_id": agent_map[agent_label]["CustomerID"],
                                "priority": priority
                            }
                        )

                        if response is None:
                            st.error("Server error. Please try again.")
                        elif response.get("error"):
                            st.error(response["error"])
                        else:
                            st.success("Ticket assigned successfully!")
                            st.rerun()


# ============================================================
# DEPARTMENT AGENT DASHBOARD
# ============================================================
def show_dept_agent_dashboard():
    """Department agent dashboard"""
    st.title("🧑‍💻 Department Agent Dashboard")

    col1, col2 = st.columns([4, 1])
    with col1:
        st.subheader(f"My Assigned Tickets (Dept: {st.session_state.dept_id})")
    with col2:
        if st.button("Logout", key="logout_btn"):
            logout()

    # Fetch assigned tickets
    tickets = api_get("/tickets/assigned")

    if not tickets:
        st.info("No assigned tickets.")
    else:
        for t in tickets:
            with st.expander(
                    f"#{t.get('ticket_id', 'N/A')} — {t.get('subject', 'N/A')} — {t.get('status', 'N/A')}"
            ):
                col1, col2 = st.columns(2)
                with col1:
                    st.write(f"**Customer:** {t.get('customer_email', 'N/A')}")
                    st.write(f"**Priority:** {t.get('priority', 'N/A')}")
                with col2:
                    st.write(f"**Status:** {t.get('status', 'N/A')}")
                    st.write(f"**Created:** {t.get('created_at', 'N/A')}")

                st.write(f"**Description:** {t.get('description', 'N/A')}")

                with st.form(f"update_status_{t.get('ticket_id', 'form')}"):
                    new_status = st.selectbox(
                        "Update Status",
                        ["IN_PROGRESS", "RESOLVED", "CLOSED"],
                        key=f"status_{t.get('ticket_id')}"
                    )

                    if st.form_submit_button("Update Status", key=f"btn_{t.get('ticket_id')}"):
                        response = api_post("/ticket/status", {
                            "ticket_id": t.get("ticket_id"),
                            "status": new_status
                        })

                        if response:
                            st.success("Status updated successfully!")
                            st.rerun()


# ============================================================
# ADMIN DASHBOARD
# ============================================================
if "refresh_tickets" not in st.session_state:
    st.session_state.refresh_tickets = False
from collections import Counter
import pandas as pd


def show_admin_dashboard():
    """Admin dashboard with full control (ADMIN ONLY)"""

    # 🔐 Frontend role guard
    if st.session_state.get("role") != "Admin":
        st.error("Unauthorized access")
        st.stop()

    st.title("🛡 Admin Dashboard")

    col1, col2 = st.columns([4, 1])
    with col1:
        st.subheader("All Tickets")
    with col2:
        if st.button("Logout"):
            logout()

    # Load reference data
    tickets = api_get("/tickets/all") or []
    st.subheader("📊 Ticket Statistics")

    if tickets:
        # Status counts
        status_counts = Counter(t.get("status") for t in tickets)

        # Priority counts
        priority_counts = Counter(t.get("priority") for t in tickets)

        # Department counts
        dept_counts = Counter(t.get("dept_name") or "Unassigned" for t in tickets)

        # Assignment stats
        assigned_count = sum(1 for t in tickets if t.get("agent_name"))
        unassigned_count = len(tickets) - assigned_count

        stats_data = [
            ["Total Tickets", len(tickets)],
            ["Assigned Tickets", assigned_count],
            ["Unassigned Tickets", unassigned_count],
        ]

        stats_df = pd.DataFrame(stats_data, columns=["Metric", "Count"])

        col1, col2 = st.columns(2)

        with col1:
            st.markdown("### 📌 Overview")
            st.dataframe(stats_df, use_container_width=True)

            st.markdown("### 📌 By Status")
            st.dataframe(
                pd.DataFrame(
                    status_counts.items(),
                    columns=["Status", "Count"]
                ),
                use_container_width=True
            )

        with col2:
            st.markdown("### 📌 By Priority")
            st.dataframe(
                pd.DataFrame(
                    priority_counts.items(),
                    columns=["Priority", "Count"]
                ),
                use_container_width=True
            )

            st.markdown("### 📌 By Department")
            st.dataframe(
                pd.DataFrame(
                    dept_counts.items(),
                    columns=["Department", "Count"]
                ),
                use_container_width=True
            )

    else:
        st.info("No tickets available for statistics.")

    agents = api_get("/agents") or []
    departments = api_get("/departments") or []

    # Build lookup maps
    agent_map = {
        f"{a['Name']} ({a['Email']})": a["CustomerID"]
        for a in agents
    }

    dept_map = {
        d["dept_name"]: d["dept_id"]
        for d in departments
    }

    if not tickets:
        st.info("No tickets found.")
        return

    for t in tickets:
        with st.expander(f"🎫 #{t['ticket_id']} — {t['subject']}"):
            col1, col2 = st.columns(2)

            with col1:
                st.write("**Customer**")
                st.write(t.get("customer_email", "N/A"))

                st.write("**Assigned Agent**")
                st.write(t.get("agent_name", "Unassigned"))

                st.write("**Department**")
                st.write(t.get("dept_name", "N/A"))

            with col2:
                st.write("**Priority**")
                st.write(t.get("priority", "N/A"))

                st.write("**Status**")
                st.write(t.get("status", "N/A"))

                st.write("**Created At**")
                st.write(t.get("created_at", "N/A"))

            st.markdown("---")

            st.write("**Description**")
            st.info(t.get("description", "N/A"))

            st.markdown("---")

            # -------- Admin Update Form --------
            with st.form(f"admin_update_{t['ticket_id']}"):
                priority_options = ["LOW", "MEDIUM", "HIGH", "URGENT"]
                status_options = ["OPEN", "IN_PROGRESS", "RESOLVED", "CLOSED"]

                new_priority = st.selectbox(
                    "Priority",
                    priority_options,
                    index=priority_options.index(t["priority"])
                    if t.get("priority") in priority_options else 0,
                    key=f"priority_{t['ticket_id']}"
                )

                new_status = st.selectbox(
                    "Status",
                    status_options,
                    index=status_options.index(t["status"])
                    if t.get("status") in status_options else 0,
                    key=f"status_{t['ticket_id']}"
                )

                new_dept = st.selectbox(
                    "Department",
                    ["— No Change —"] + list(dept_map.keys()),
                    key=f"dept_{t['ticket_id']}"
                )

                new_agent = st.selectbox(
                    "Assigned Agent",
                    ["— No Change —"] + list(agent_map.keys()),
                    key=f"agent_{t['ticket_id']}"
                )

                submitted = st.form_submit_button("Update Ticket")

                if submitted:
                    payload = {
                        "ticket_id": t["ticket_id"],
                        "priority": new_priority,
                        "status": new_status
                    }

                    if new_dept != "— No Change —":
                        payload["dept_id"] = dept_map[new_dept]

                    if new_agent != "— No Change —":
                        payload["assigned_agent_id"] = agent_map[new_agent]

                    response = api_post("/admin/ticket/update", payload)

                    if response.get("error"):
                        st.error(response.get("error"))
                    else:
                        st.success("Ticket updated successfully!")
                        st.session_state.refresh_tickets = True
                        st.rerun()

def show_agent_dashboard():
    """Personal dashboard for support agents (NON-triage)"""

    # 🔐 Hard security check
    if (
        st.session_state.get("role") != "Agent"
        or st.session_state.get("is_triage")
    ):
        st.error("Unauthorized")
        st.stop()

    st.title("🎧 My Assigned Tickets")

    col1, col2 = st.columns([4, 1])
    with col1:
        st.subheader("Tickets Assigned to Me")
    with col2:
        if st.button("Logout"):
            logout()

    # Fetch assigned tickets
    tickets = api_get("/tickets/assigned/me") or []

    if not tickets:
        st.info("No tickets assigned to you yet.")
        return

    for t in tickets:
        with st.expander(f"🎫 #{t['ticket_id']} — {t['subject']}"):
            st.write(f"**Customer:** {t.get('customer_email', 'N/A')}")
            st.write(f"**Created:** {t.get('created_at', 'N/A')}")

            st.markdown("---")

            st.write("**Description**")
            st.info(t.get("description", "N/A"))

            st.markdown("---")

            # -------- Agent Update Form --------
            with st.form(f"agent_update_{t['ticket_id']}"):
                priority_options = ["LOW", "MEDIUM", "HIGH", "URGENT"]
                status_options = ["OPEN", "IN_PROGRESS", "RESOLVED"]

                new_priority = st.selectbox(
                    "Priority",
                    priority_options,
                    index=priority_options.index(t["priority"])
                    if t.get("priority") in priority_options else 0,
                    key=f"agent_priority_{t['ticket_id']}"
                )

                new_status = st.selectbox(
                    "Status",
                    status_options,
                    index=status_options.index(t["status"])
                    if t.get("status") in status_options else 0,
                    key=f"agent_status_{t['ticket_id']}"
                )

                submitted = st.form_submit_button("Update Ticket")

                if submitted:
                    response = api_post(
                        "/agent/ticket/update",
                        {
                            "ticket_id": t["ticket_id"],
                            "priority": new_priority,
                            "status": new_status,
                        },
                    )

                    if response is None:
                        st.error("Server error. Please try again.")
                    elif response.get("error"):
                        st.error(response["error"])
                    else:
                        st.success("Ticket updated successfully!")
                        st.rerun()


# ============================================================
# MAIN APP FLOW
# ============================================================


def main_router():
    if not st.session_state.logged_in:
        show_login_register()
        return

    role = st.session_state.role
    is_triage = st.session_state.get("is_triage")
    dept_id = st.session_state.get("dept_id")

    if role == "Admin":
        show_admin_dashboard()

    elif role == "Agent" and is_triage:
        show_local_agent_dashboard()

    elif role == "Agent" and dept_id is not None:
        show_agent_dashboard()

    elif role == "Customer":
        show_customer_dashboard()

    else:
        st.error("Misconfigured account. Contact admin.")
        if st.button("Logout"):
            logout()
main_router()
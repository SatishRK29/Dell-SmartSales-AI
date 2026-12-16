
import os
import json
import re
from datetime import date, datetime, time
from time import perf_counter
import streamlit as st
from pathlib import Path
from groq import Groq
from integrations.sales import record_sale, get_sales_records
from evaluation.quality_checks import run_quality_checks
from evaluation.quality_checks import run_quality_checks


from reporting.analytics import (
    get_monthly_sales,
    get_product_performance,
    get_lead_conversion_analysis,
    get_top_customers,
    export_analytics_csv
)


from database.db import (
    initialize_database,
    add_lead,
    get_leads,
    get_products,
    log_interaction,
    log_event,
    get_conversation_history,
    update_lead_preferences
)

from agent.memory import build_customer_context
from agent.qualification import (
    qualify_lead,
    get_qualification_summary
)
from agent.objections import (
    detect_objection,
    handle_objection
)

from integrations.followups import (
    schedule_followup,
    get_followups,
    complete_followup,
    cancel_followup,
    get_followup_summary
)

from reporting.metrics import get_reporting_data, build_management_report


# ==================================================
# 1. CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parent


def load_env():
    env_file = BASE_DIR / ".env"

    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()

            if not line or line.startswith("#") or "=" not in line:
                continue

            key, value = line.split("=", 1)

            os.environ.setdefault(
                key.strip(),
                value.strip().strip('"').strip("'")
            )


load_env()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv(
    "GROQ_MODEL",
    "openai/gpt-oss-120b"
)

st.set_page_config(
    page_title="Dell SmartSales AI",
    page_icon="💻",
    layout="wide"
)


# ==================================================
# 2. DATABASE INITIALIZATION
# ==================================================

initialize_database()


# ==================================================
# 3. SESSION STATE
# ==================================================

if "lead_id" not in st.session_state:
    st.session_state.lead_id = None

if "messages" not in st.session_state:
    st.session_state.messages = []


# ==================================================
# 4. GROQ CLIENT
# ==================================================

@st.cache_resource
def get_groq_client(api_key):
    return Groq(api_key=api_key)


# ==================================================
# 5. CUSTOMER MEMORY
# ==================================================

def get_memory(lead_id):
    return build_customer_context(lead_id) or {}


def load_customer_conversation(lead_id):

    history = get_conversation_history(lead_id)
    messages = []

    for item in history:

        if item.get("customer_message"):
            messages.append({
                "role": "user",
                "content": item["customer_message"]
            })

        if item.get("agent_response"):
            messages.append({
                "role": "assistant",
                "content": item["agent_response"]
            })

    return messages


# ==================================================
# 6. BUDGET DETECTION AND UPDATES
# ==================================================

def detect_budget_change(message):

    text = message.lower().replace("₹", " rs ")

    pattern = (
        r"\bbudget\b"
        r"[^0-9]{0,40}"
        r"(\d[\d,]*(?:\.\d+)?\s*(?:k|lakh|lakhs)?)"
    )

    match = re.search(pattern, text, re.IGNORECASE)

    if not match:
        return None

    amount_text = match.group(1).lower()
    amount_text = amount_text.replace(",", "").strip()

    try:

        if amount_text.endswith("lakhs"):
            amount = float(amount_text[:-5].strip()) * 100000

        elif amount_text.endswith("lakh"):
            amount = float(amount_text[:-4].strip()) * 100000

        elif amount_text.endswith("k"):
            amount = float(amount_text[:-1].strip()) * 1000

        else:
            amount = float(amount_text)

        if amount <= 0 or amount > 100000000:
            return None

        return amount

    except ValueError:
        return None


def update_customer_budget(lead_id, message):

    new_budget = detect_budget_change(message)

    if new_budget is None:
        return None

    updated = update_lead_preferences(
        lead_id=lead_id,
        budget=new_budget
    )

    return new_budget if updated else None


# ==================================================
# 7. CUSTOMER PREFERENCE DETECTION
# ==================================================

def detect_customer_preferences(message):

    text = message.lower()

    use_case = None
    preferred_category = None

    use_case_keywords = {
        "Video Editing": [
            "video editing",
            "video editor",
            "editing videos"
        ],
        "Programming": [
            "programming",
            "coding",
            "software development",
            "developer"
        ],
        "Gaming": [
            "gaming",
            "play games",
            "playing games"
        ],
        "Designing": [
            "designing",
            "graphic design",
            "graphic designer",
            "graphic designing"
        ],
        "Office Work": [
            "office work",
            "office use",
            "business work"
        ],
        "Student": [
            "student",
            "college work",
            "school work",
            "studies"
        ],
        "Everyday Use": [
            "everyday use",
            "daily use",
            "basic use"
        ]
    }

    for category, keywords in use_case_keywords.items():

        if any(keyword in text for keyword in keywords):
            use_case = category
            break

    category_keywords = {
        "Gaming": [
            "gaming laptop",
            "gaming series"
        ],
        "Creator": [
            "creator laptop",
            "creator series",
            "content creation"
        ],
        "Productivity": [
            "productivity laptop",
            "productivity series"
        ],
        "Professional": [
            "workstation",
            "professional laptop"
        ]
    }

    for category, keywords in category_keywords.items():

        if any(keyword in text for keyword in keywords):
            preferred_category = category
            break

    return use_case, preferred_category


def update_customer_preferences(lead_id, message):

    use_case, preferred_category = (
        detect_customer_preferences(message)
    )

    if use_case is None and preferred_category is None:
        return None, None

    updated = update_lead_preferences(
        lead_id=lead_id,
        use_case=use_case,
        preferred_category=preferred_category
    )

    if updated:
        return use_case, preferred_category

    return None, None


# ==================================================
# 8. PRODUCT CATALOGUE
# ==================================================

def get_product_context():

    products = get_products()

    return [
        {
            "name": p.get("name"),
            "category": p.get("category"),
            "processor": p.get("processor"),
            "ram_gb": p.get("ram_gb"),
            "storage_gb": p.get("storage_gb"),
            "gpu": p.get("gpu"),
            "display": p.get("display"),
            "price": p.get("price"),
            "description": p.get("description")
        }
        for p in products
    ]


# ==================================================
# 9. AI SALES AGENT WITH OBJECTION HANDLING
# ==================================================

def generate_ai_response(lead_id, customer_message):

    if not GROQ_API_KEY:
        raise ValueError(
            "Groq API key is missing. Check your .env file."
        )

    client = get_groq_client(GROQ_API_KEY)

    memory = get_memory(lead_id)
    products = get_product_context()

    # Detect customer objection.

    objection_result = handle_objection(customer_message)
    objection_type = objection_result["objection"]

    system_prompt = f"""
You are Dell SmartSales AI, a professional Dell laptop
sales assistant.

YOUR RESPONSIBILITIES:

1. Understand customer requirements.
2. Recommend suitable Dell laptops.
3. Explain specifications clearly.
4. Handle customer objections.
5. Compare available products.
6. Provide friendly and professional sales assistance.
7. Remember previous customer conversations.
8. Help customers make informed purchasing decisions.

CUSTOMER PROFILE:

{json.dumps(memory, indent=2, default=str)}

AVAILABLE DELL PRODUCTS:

{json.dumps(products, indent=2, default=str)}

DETECTED CUSTOMER OBJECTION:

{objection_type}

OBJECTION HANDLING INSTRUCTIONS:

- Price: Respect the customer's budget and find suitable
  available alternatives.
- Discount: Never invent discounts, offers or promotions.
  Explain that the catalogue does not confirm any special offer.
- Competitor: Compare only verified specifications and prices.
  Never make unsupported claims about other brands.
- Thinking: Respect the customer's decision and offer a
  concise summary if useful.
- Confusion: Explain the available choices simply.
- Trust: Discuss only verified catalogue information.
  Never invent warranty or support details.
- General: Respond naturally to the customer's question.

IMPORTANT BUSINESS RULES:

- Recommend only products in the available catalogue.
- Never invent product names, specifications or prices.
- Always respect the latest saved customer budget.
- Use the latest saved usage and category preferences.
- Use previous conversations when relevant.
- Do not ask for information already saved.
- Never invent customer details.
- If no suitable product exists, explain honestly.
- Never claim that a purchase has been completed.
- Never promise discounts, delivery dates or warranties
  unless verified information is provided.

PRODUCT RECOMMENDATION RULES:

- Compare products using actual catalogue specifications.
- Explain why a product matches the customer's needs.
- Clearly mention when a product exceeds the budget.
- Do not describe integrated graphics as suitable for
  demanding gaming.
- If a specification is missing, say it is not listed.
- Do not recommend products outside the catalogue.

CONVERSATION STYLE:

- Friendly and professional.
- Clear and easy to understand.
- Use bullet points for specifications.
- Use tables when comparing multiple products.
- Ask only one relevant follow-up question when needed.
"""

    messages = [
        {
            "role": "system",
            "content": system_prompt
        }
    ]

    recent_messages = st.session_state.messages[-13:]

    # Prevent duplicate current customer message.

    if (
        recent_messages
        and recent_messages[-1]["role"] == "user"
        and recent_messages[-1]["content"] == customer_message
    ):
        recent_messages = recent_messages[:-1]

    for message in recent_messages[-12:]:

        if message["role"] in ["user", "assistant"]:

            messages.append({
                "role": message["role"],
                "content": message["content"]
            })

    messages.append({
        "role": "user",
        "content": customer_message
    })

    # Measure the real Groq request duration.
    request_started = perf_counter()

    response = client.chat.completions.create(
        model=GROQ_MODEL,
        messages=messages,
        temperature=0.2,
        max_tokens=1200
    )

    latency_ms = round((perf_counter() - request_started) * 1000, 2)
    answer = response.choices[0].message.content

    # Capture usage returned by Groq. Some model responses may omit usage.
    usage = getattr(response, "usage", None)
    prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
    completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
    total_tokens = int(
        getattr(usage, "total_tokens", 0)
        or (prompt_tokens + completion_tokens)
    )

    # Cost is deliberately recorded as 0 until verified model pricing is
    # configured. Token usage and latency are actual response metadata.
    event_details = {
        "provider": "Groq",
        "model": GROQ_MODEL,
        "lead_id": lead_id,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "usage_available": usage is not None
    }

    try:
        log_event(
            event_type="groq_chat_completion",
            details=json.dumps(event_details),
            latency_ms=latency_ms,
            cost_usd=0.0
        )
    except Exception as logging_error:
        # Do not fail a customer conversation if analytics logging fails.
        print(f"AI event logging warning: {logging_error}")

    if not answer:
        raise ValueError("AI returned an empty response.")

    return answer, objection_type


# ==================================================
# 10. APPLICATION HEADER
# ==================================================

st.title("💻 Dell SmartSales AI")

st.subheader("AI-Powered Autonomous Laptop Sales Agent")

st.markdown("""
Discover the right Dell laptop with intelligent recommendations,
personalised assistance and customer memory.
""")

st.divider()


# ==================================================
# 11. SALES DASHBOARD
# ==================================================

leads = get_leads()
products = get_products()

qualification_results = [
    qualify_lead(lead)
    for lead in leads
]

qualified_leads = [
    r for r in qualification_results
    if r["qualification_status"] == "qualified"
]

needs_information = [
    r for r in qualification_results
    if r["qualification_status"] == "needs_information"
]

not_qualified = [
    r for r in qualification_results
    if r["qualification_status"] == "not_qualified"
]

st.header("📊 Sales Dashboard")

col1, col2, col3, col4 = st.columns(4)

col1.metric("Total Leads", len(leads))
col2.metric("Qualified Leads", len(qualified_leads))
col3.metric("Needs Information", len(needs_information))
col4.metric("Products", len(products))

st.divider()


# ==================================================
# 12. LEAD QUALIFICATION DASHBOARD
# ==================================================

st.header("🎯 Lead Qualification")

if qualification_results:

    qualification_table = []

    for result in qualification_results:

        qualification_table.append({
            "Lead ID": result["lead_id"],
            "Customer": result["customer_name"],
            "Score": f"{result['qualification_score']}/100",
            "Status": result["qualification_status"].replace(
                "_", " "
            ).title(),
            "Consent": (
                "Yes" if result["consent"] else "No"
            ),
            "Contact Allowed": (
                "Yes" if result["contact_allowed"] else "No"
            )
        })

    st.dataframe(
        qualification_table,
        use_container_width=True,
        hide_index=True
    )

    st.subheader("Individual Qualification Reports")

    for result in qualification_results:

        status = result["qualification_status"].replace(
            "_", " "
        ).title()

        with st.expander(
            f"{result['customer_name']} — {status} "
            f"({result['qualification_score']}/100)"
        ):

            st.write(
                f"**Lead ID:** {result['lead_id']}"
            )

            st.write(
                f"**Score:** {result['qualification_score']}/100"
            )

            st.write(
                f"**Status:** {status}"
            )

            st.write(
                f"**Consent:** "
                f"{'Yes' if result['consent'] else 'No'}"
            )

            st.write(
                f"**Contact Allowed:** "
                f"{'Yes' if result['contact_allowed'] else 'No'}"
            )

            st.write("**Positive Signals:**")

            for reason in result["reasons"]:
                st.write(f"- {reason}")

            st.write("**Missing Information:**")

            if result["missing_information"]:

                for item in result["missing_information"]:
                    st.write(f"- {item}")

            else:
                st.write("No missing information.")

            st.info(
                "Recommended Action: "
                + result["recommended_action"]
            )

            with st.popover("View Full Report"):

                st.code(
                    get_qualification_summary(result),
                    language="text"
                )

else:

    st.info("No customer leads available yet.")


st.divider()


# ==================================================
# 13. CUSTOMER MANAGEMENT
# ==================================================

st.sidebar.title("👤 Customer Management")

customer_mode = st.sidebar.radio(
    "Customer Option",
    ["New Customer", "Existing Customer"]
)


if customer_mode == "New Customer":

    with st.sidebar.form("new_customer_form"):

        st.subheader("Customer Details")

        name = st.text_input("Customer Name")
        email = st.text_input("Email")
        phone = st.text_input("Phone Number")

        budget = st.number_input(
            "Budget (₹)",
            min_value=0,
            value=150000,
            step=5000
        )

        use_case = st.selectbox(
            "Laptop Usage",
            [
                "Gaming",
                "Office Work",
                "Programming",
                "Designing",
                "Video Editing",
                "Student",
                "Everyday Use"
            ]
        )

        consent = st.checkbox(
            "I agree to receive sales follow-ups"
        )

        submitted = st.form_submit_button(
            "Start Conversation",
            use_container_width=True
        )

        if submitted:

            if not name.strip():

                st.sidebar.error("Please enter customer name.")

            else:

                try:

                    lead_id = add_lead(
                        name=name.strip(),
                        email=email.strip() or None,
                        phone=phone.strip() or None,
                        budget=budget,
                        use_case=use_case,
                        preferred_category=None,
                        consent=consent
                    )

                    st.session_state.lead_id = lead_id
                    st.session_state.messages = []

                    st.sidebar.success(
                        f"Customer created! Lead ID: {lead_id}"
                    )

                    st.rerun()

                except Exception as e:

                    st.sidebar.error(str(e))


else:

    if leads:

        lead_options = {
            f"{lead['name']} (ID: {lead['id']})": lead["id"]
            for lead in leads
        }

        selected_customer = st.sidebar.selectbox(
            "Select Customer",
            list(lead_options.keys())
        )

        if st.sidebar.button(
            "Load Customer",
            use_container_width=True
        ):

            selected_lead_id = lead_options[selected_customer]

            try:

                st.session_state.lead_id = selected_lead_id

                st.session_state.messages = (
                    load_customer_conversation(selected_lead_id)
                )

                st.sidebar.success("Customer conversation loaded.")

                st.rerun()

            except Exception as e:

                st.sidebar.error(
                    f"Could not load conversation: {str(e)}"
                )

    else:

        st.sidebar.info("No customers available yet.")


# ==================================================
# 14. AI SALES AGENT CHAT
# ==================================================

st.header("🤖 AI Sales Agent")

if not st.session_state.lead_id:

    st.info(
        "Create a new customer or load an existing customer "
        "from the sidebar to start chatting."
    )

else:

    lead_id = st.session_state.lead_id

    current_customer = next(
        (
            lead for lead in get_leads()
            if lead["id"] == lead_id
        ),
        None
    )

    if current_customer:

        st.success(
            f"Connected Customer: {current_customer['name']} "
            f"| Lead ID: {lead_id}"
        )

    for message in st.session_state.messages:

        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    customer_message = st.chat_input(
        "Ask about Dell laptops, prices or recommendations..."
    )

    if customer_message:

        st.session_state.messages.append({
            "role": "user",
            "content": customer_message
        })

        with st.chat_message("user"):
            st.markdown(customer_message)

        # Update saved budget.

        try:

            updated_budget = update_customer_budget(
                lead_id,
                customer_message
            )

            if updated_budget is not None:

                st.toast(
                    f"Budget updated to ₹{updated_budget:,.0f}"
                )

        except Exception as e:

            st.warning(f"Budget update error: {str(e)}")

        # Update saved preferences.

        try:

            updated_use_case, updated_category = (
                update_customer_preferences(
                    lead_id,
                    customer_message
                )
            )

            if updated_use_case or updated_category:

                updates = []

                if updated_use_case:
                    updates.append(f"Usage: {updated_use_case}")

                if updated_category:
                    updates.append(f"Category: {updated_category}")

                st.toast(
                    "Preferences updated: "
                    + ", ".join(updates)
                )

        except Exception as e:

            st.warning(f"Preference update error: {str(e)}")

        # Detect objection.

        objection_type = detect_objection(customer_message)

        if objection_type != "general":

            st.caption(
                f"Detected customer objection: "
                f"{objection_type.title()}"
            )

        # Generate AI response.

        with st.chat_message("assistant"):

            with st.spinner("Dell AI is thinking..."):

                try:

                    ai_response, detected_objection = (
                        generate_ai_response(
                            lead_id,
                            customer_message
                        )
                    )

                    st.markdown(ai_response)

                    # Save conversation in database.

                    log_interaction(
                        lead_id=lead_id,
                        customer_message=customer_message,
                        agent_response=ai_response,
                        intent=(
                            detected_objection
                            if detected_objection != "general"
                            else "sales_assistance"
                        )
                    )

                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": ai_response
                    })

                except Exception as e:

                    st.error(f"AI Error: {str(e)}")

                    st.session_state.messages.pop()

        st.rerun()


# ==================================================
# 15. CUSTOMER FOLLOW-UP MANAGEMENT
# ==================================================

st.divider()
st.header("📅 Customer Follow-ups")

# Display overall follow-up statistics.
try:
    followup_summary = get_followup_summary()

    fcol1, fcol2, fcol3, fcol4 = st.columns(4)
    fcol1.metric("Scheduled", followup_summary.get("scheduled", 0))
    fcol2.metric("Completed", followup_summary.get("completed", 0))
    fcol3.metric("Cancelled", followup_summary.get("cancelled", 0))
    fcol4.metric("Total Follow-ups", followup_summary.get("total", 0))
except Exception as e:
    st.error(f"Could not load follow-up statistics: {e}")

# Find the currently selected customer.
active_lead_id = st.session_state.get("lead_id")
active_lead = next(
    (lead for lead in get_leads() if lead["id"] == active_lead_id),
    None
) if active_lead_id else None

if active_lead:
    st.subheader(f"Schedule for {active_lead['name']}")

    if not active_lead.get("consent"):
        st.warning(
            "This customer has not given consent for sales follow-ups. "
            "A follow-up cannot be scheduled until consent is provided."
        )
    else:
        with st.form("schedule_customer_followup_form"):
            followup_date = st.date_input(
                "Follow-up date",
                value=date.today(),
                min_value=date.today()
            )
            followup_time = st.time_input(
                "Follow-up time",
                value=time(10, 0)
            )
            followup_channel = st.selectbox(
                "Contact channel",
                ["email", "whatsapp", "phone"]
            )
            custom_message = st.text_area(
                "Follow-up message (optional)",
                placeholder="Leave blank to generate a standard follow-up message."
            )
            schedule_submitted = st.form_submit_button(
                "Schedule Follow-up",
                use_container_width=True
            )

        if schedule_submitted:
            scheduled_at = datetime.combine(followup_date, followup_time)
            result = schedule_followup(
                lead_id=active_lead_id,
                scheduled_at=scheduled_at,
                channel=followup_channel,
                message=custom_message.strip() or None
            )

            if result.get("success"):
                st.success(
                    f"Follow-up scheduled successfully. ID: {result.get('followup_id')}"
                )
                st.rerun()
            else:
                st.error(result.get("message", "Could not schedule follow-up."))
else:
    st.info("Create or load a customer from the sidebar to schedule a follow-up.")

st.subheader("Follow-up Records")

try:
    followup_records = get_followups()

    if followup_records:
        for followup in followup_records:
            followup_id = followup.get("id")
            customer_name = followup.get("customer_name") or followup.get("name") or f"Lead {followup.get('lead_id')}"
            status = (followup.get("status") or "unknown").lower()
            scheduled_at_text = followup.get("scheduled_at", "Not specified")
            channel = followup.get("channel", "Not specified")
            message = followup.get("message", "")

            with st.expander(
                f"{customer_name} — {status.title()} — {scheduled_at_text}"
            ):
                st.write(f"**Follow-up ID:** {followup_id}")
                st.write(f"**Customer:** {customer_name}")
                st.write(f"**Channel:** {channel}")
                st.write(f"**Scheduled at:** {scheduled_at_text}")
                st.write(f"**Status:** {status.title()}")
                st.write(f"**Message:** {message or 'No message saved.'}")

                if status == "scheduled":
                    action_col1, action_col2 = st.columns(2)
                    if action_col1.button(
                        "Mark Completed",
                        key=f"complete_followup_{followup_id}",
                        use_container_width=True
                    ):
                        if complete_followup(followup_id):
                            st.success("Follow-up marked as completed.")
                        else:
                            st.warning("The follow-up could not be updated.")
                        st.rerun()

                    if action_col2.button(
                        "Cancel Follow-up",
                        key=f"cancel_followup_{followup_id}",
                        use_container_width=True
                    ):
                        if cancel_followup(followup_id):
                            st.success("Follow-up cancelled.")
                        else:
                            st.warning("The follow-up could not be cancelled.")
                        st.rerun()
    else:
        st.info("No follow-ups have been scheduled yet.")
except Exception as e:
    st.error(f"Could not load follow-up records: {e}")

st.caption(
    "Note: This module stores and tracks follow-ups. It does not send emails, "
    "WhatsApp messages or phone calls automatically."
)




# ==================================================
# SALES CONVERSION TRACKING
# ==================================================

st.divider()
st.header("💰 Sales Conversion Tracking")

st.caption(
    "Record and manage customer purchases."
)

if leads and products:

    lead_options = {
        f"{lead['name']} (ID: {lead['id']})": lead["id"]
        for lead in leads
    }

    product_options = {
        f"{product['name']} - ₹{float(product.get('price') or 0):,.0f}":
        product
        for product in products
        if product.get("active", 1)
    }

    if product_options:

        col1, col2 = st.columns(2)

        with col1:
            selected_customer = st.selectbox(
                "Select Customer",
                list(lead_options.keys()),
                key="sale_customer"
            )

        with col2:
            selected_product_name = st.selectbox(
                "Select Dell Product",
                list(product_options.keys()),
                key="sale_product"
            )

        selected_product = product_options[selected_product_name]

        with st.form("sales_conversion_form"):

            sale_amount = st.number_input(
                "Final Sale Amount (₹)",
                min_value=1.0,
                value=max(
                    1.0,
                    float(selected_product.get("price") or 0)
                ),
                step=1000.0
            )

            sale_status = st.selectbox(
                "Sale Status",
                ["completed", "pending", "cancelled"],
                format_func=lambda x: x.title()
            )

            submitted = st.form_submit_button(
                "Record Sale",
                use_container_width=True
            )

        if submitted:

            result = record_sale(
                lead_id=lead_options[selected_customer],
                product_id=selected_product["id"],
                amount=sale_amount,
                status=sale_status
            )

            if result["success"]:
                st.success(
                    f"{result['message']} Sale ID: {result['sale_id']}"
                )
                st.rerun()
            else:
                st.error(result["message"])

    else:
        st.warning("No active products available.")

else:
    st.info("Add customers and products before recording sales.")


# DISPLAY SALES RECORDS

st.subheader("📋 Sales Records")

try:

    sales_records = get_sales_records()

    if sales_records:

        st.dataframe(
            [
                {
                    "Sale ID": sale["id"],
                    "Customer": sale["customer_name"],
                    "Product": sale["product_name"],
                    "Amount": f"₹{float(sale['amount']):,.0f}",
                    "Status": str(sale["status"]).title(),
                    "Date": sale["created_at"]
                }
                for sale in sales_records
            ],
            use_container_width=True,
            hide_index=True
        )

    else:
        st.info("No sales recorded yet.")

except Exception as e:
    st.error(f"Sales loading error: {e}")



# ==================================================
# 16. REPORTING DASHBOARD
# ==================================================

st.divider()
st.header("📈 Reporting Dashboard")
st.caption("Live summaries calculated from the records currently stored in the sales database.")

try:
    report_data = get_reporting_data()

    rcol1, rcol2, rcol3, rcol4 = st.columns(4)
    rcol1.metric("Total Leads", report_data["total_leads"])
    rcol2.metric("Interactions", report_data["total_interactions"])
    rcol3.metric("Converted Sales", report_data["converted_sales"])
    rcol4.metric("Conversion Rate", f"{report_data['conversion_rate']:.1f}%")

    rcol5, rcol6, rcol7, rcol8 = st.columns(4)
    rcol5.metric("Recorded Revenue", f"₹{report_data['revenue']:,.0f}")
    rcol6.metric("Scheduled Follow-ups", report_data["scheduled_followups"])
    rcol7.metric("Completed Follow-ups", report_data["completed_followups"])
    rcol8.metric("Cancelled Follow-ups", report_data["cancelled_followups"])

    chart_col1, chart_col2 = st.columns(2)
    with chart_col1:
        st.subheader("Converted Sales by Product")
        if report_data["product_sales"]:
            product_chart = {
                item["product"]: int(item["units"])
                for item in report_data["product_sales"]
            }
            st.bar_chart(product_chart)
        else:
            st.info("No converted sales yet. Record a sale in the sales database to populate this chart.")

    with chart_col2:
        st.subheader("Customer Intent / Interaction Types")
        if report_data["intent_breakdown"]:
            intent_chart = {
                item["intent"]: int(item["interactions"])
                for item in report_data["intent_breakdown"]
            }
            st.bar_chart(intent_chart)
        else:
            st.info("No interaction data available yet.")

    st.subheader("Lead Activity Summary")
    if report_data["lead_activity"]:
        st.dataframe(report_data["lead_activity"], use_container_width=True, hide_index=True)
    else:
        st.info("No lead activity available yet.")

    st.subheader("AI Performance and Cost")
    acol1, acol2, acol3 = st.columns(3)
    acol1.metric("Logged Events", report_data["event_count"])
    acol2.metric("Average Latency", f"{report_data['avg_latency_ms']:.1f} ms")
    acol3.metric("Recorded AI Cost", f"${report_data['total_cost_usd']:.6f}")
    st.caption(
        "Latency and token usage are captured from Groq responses. "
        "API cost remains $0 until verified model pricing is configured."
    )

    # Detailed AI monitoring from the event records.
    st.subheader("Groq AI Usage Details")
    try:
        from database.db import get_connection

        ai_conn = get_connection()
        try:
            ai_rows = ai_conn.execute(
                """
                SELECT created_at, latency_ms, details
                FROM events
                WHERE event_type = 'groq_chat_completion'
                ORDER BY created_at DESC
                """
            ).fetchall()
        finally:
            ai_conn.close()

        ai_events = []
        for ai_row in ai_rows:
            try:
                detail = json.loads(ai_row["details"] or "{}")
            except (TypeError, json.JSONDecodeError):
                detail = {}

            ai_events.append({
                "Date": ai_row["created_at"],
                "Model": detail.get("model", GROQ_MODEL),
                "Prompt Tokens": int(detail.get("prompt_tokens", 0) or 0),
                "Completion Tokens": int(detail.get("completion_tokens", 0) or 0),
                "Total Tokens": int(detail.get("total_tokens", 0) or 0),
                "Latency (ms)": float(ai_row["latency_ms"] or 0)
            })

        if ai_events:
            ai_total_tokens = sum(item["Total Tokens"] for item in ai_events)
            ai_avg_latency = sum(item["Latency (ms)"] for item in ai_events) / len(ai_events)
            ai_last = ai_events[0]

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Groq Requests", len(ai_events))
            m2.metric("Total Tokens", f"{ai_total_tokens:,}")
            m3.metric("Average Latency", f"{ai_avg_latency:,.1f} ms")
            m4.metric("Latest Request", f"{ai_last['Latency (ms)']:,.1f} ms")

            st.dataframe(ai_events, use_container_width=True, hide_index=True)
        else:
            st.info(
                "No Groq requests have been logged yet. Send a message in the AI chat "
                "to create the first monitoring record."
            )
    except Exception as monitoring_error:
        st.warning(f"Could not load detailed AI usage: {monitoring_error}")

    management_report = build_management_report(report_data)
    st.download_button(
        "⬇️ Download Management Report",
        data=management_report,
        file_name=f"dell_smartsales_management_report_{report_data['report_date']}.txt",
        mime="text/plain",
        use_container_width=True
    )

except Exception as e:
    st.error(f"Could not generate reporting dashboard: {e}")



# ==================================================
# SALES PERFORMANCE ANALYTICS
# ==================================================

st.divider()
st.header("📈 Sales Performance Analytics")

st.caption(
    "Analyse revenue trends, product performance "
    "and customer conversions."
)

# Monthly Sales

st.subheader("Monthly Revenue Trend")

monthly_data = get_monthly_sales()

if monthly_data:

    import pandas as pd

    monthly_df = pd.DataFrame(monthly_data)
    monthly_df["revenue"] = pd.to_numeric(
        monthly_df["revenue"], errors="coerce"
    ).fillna(0)

    monthly_chart_df = monthly_df.set_index("month")[["revenue"]]
    monthly_chart_df.columns = ["Revenue (₹)"]

    st.bar_chart(
        monthly_chart_df,
        y_label="Revenue (₹)"
    )

    st.dataframe(
        monthly_df,
        use_container_width=True,
        hide_index=True
    )

else:
    st.info("No completed sales available for monthly analysis.")


# Product Performance

st.subheader("Product Performance")

product_data = get_product_performance()

if product_data:

    product_chart = {
        row["product_name"]: float(row["revenue"] or 0)
        for row in product_data
    }

    st.bar_chart(product_chart)

    st.dataframe(
        product_data,
        use_container_width=True,
        hide_index=True
    )

else:
    st.info("No completed product sales available.")


# Lead Conversion Analysis

st.subheader("Lead Conversion Analysis")

conversion_data = get_lead_conversion_analysis()

col1, col2, col3 = st.columns(3)

col1.metric(
    "Total Leads",
    conversion_data["total_leads"]
)

col2.metric(
    "Converted Customers",
    conversion_data["converted_leads"]
)

col3.metric(
    "Conversion Rate",
    f'{conversion_data["conversion_rate"]}%'
)

st.progress(
    min(conversion_data["conversion_rate"] / 100, 1.0)
)


# Top Customers

st.subheader("Top Customers")

customer_data = get_top_customers()

if customer_data:

    st.dataframe(
        [
            {
                "Customer": row["customer_name"],
                "Purchases": row["total_purchases"],
                "Total Spent": f'₹{float(row["total_spent"] or 0):,.2f}'
            }
            for row in customer_data
        ],
        use_container_width=True,
        hide_index=True
    )

else:
    st.info("No completed customer purchases available.")


# CSV Export

st.subheader("Export Sales Analytics")

csv_data = export_analytics_csv()

st.download_button(
    label="📥 Download Sales Report (CSV)",
    data=csv_data,
    file_name="dell_sales_analytics.csv",
    mime="text/csv",
    use_container_width=True
)



# ==================================================
# 17. PRODUCT CATALOGUE
# ==================================================

st.divider()

st.header("💻 Available Dell Products")

if products:

    for product in products:

        price = float(product.get("price") or 0)

        with st.expander(
            f"{product['name']} - ₹{price:,.0f}"
        ):

            st.write(
                f"**Category:** {product.get('category') or 'N/A'}"
            )

            st.write(
                f"**Processor:** {product.get('processor') or 'N/A'}"
            )

            st.write(
                f"**RAM:** {product.get('ram_gb') or 'N/A'} GB"
            )

            st.write(
                f"**Storage:** {product.get('storage_gb') or 'N/A'} GB"
            )

            st.write(
                f"**GPU:** {product.get('gpu') or 'N/A'}"
            )

            st.write(
                f"**Display:** {product.get('display') or 'N/A'}"
            )

            st.write(
                product.get("description") or ""
            )

else:

    st.warning(
        "No products found. Run seed_database.py first."
    )


# ==================================================
# 18. PROJECT STATUS
# ==================================================

st.divider()

st.header("⚙️ Project Status")

st.write("Database: Connected")
st.write(
    "Groq AI:",
    "Connected" if GROQ_API_KEY else "API key missing"
)
st.write("Customer Memory: Integrated")
st.write("Automatic Budget Updates: Integrated")
st.write("Customer Preferences: Integrated")
st.write("Lead Qualification: Integrated")
st.write("Objection Detection: Integrated")
st.write("Objection Handling: Integrated")
st.write("Product Catalogue: Integrated")
st.write("Conversation Logging: Enabled")
st.write("Follow-up Scheduling: Integrated")
st.write("Follow-up Tracking: Integrated")
st.write("Automatic Message Sending: Not configured")
st.write("Reporting Dashboard: Integrated")
st.write("Management Report Export: Available")
st.write("Groq Latency Monitoring: Integrated")
st.write("Groq Token Usage Tracking: Integrated")
st.write("AI API Cost: Not calculated until verified pricing is configured")



# ==================================================
# 19. AI QUALITY EVALUATION
# ==================================================

st.divider()

st.header("🧪 AI Quality Evaluation")

st.caption(
    "Run automated tests to evaluate the reliability "
    "of the Dell SmartSales AI system."
)

if "quality_report" not in st.session_state:
    st.session_state["quality_report"] = None

if st.button(
    "▶ Run AI Quality Tests",
    use_container_width=True,
    key="run_quality_tests"
):

    with st.spinner("Running AI quality tests..."):
        try:
            st.session_state["quality_report"] = (
                run_quality_checks()
            )

        except Exception as error:
            st.error(f"Evaluation failed: {error}")

report = st.session_state["quality_report"]

if report:

    st.subheader("Evaluation Summary")

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Total Tests",
        report["total_tests"]
    )

    col2.metric(
        "Passed",
        report["passed"]
    )

    col3.metric(
        "Failed",
        report["failed"]
    )

    col4.metric(
        "Pass Percentage",
        f'{report["pass_percentage"]}%'
    )

    st.progress(
        report["pass_percentage"] / 100
    )

    st.subheader("Test Results")

    st.dataframe(
        report["results"],
        use_container_width=True,
        hide_index=True
    )

    if report["failed"] == 0:
        st.success(
            "All AI quality tests passed successfully!"
        )
    else:
        st.warning(
            f'{report["failed"]} test(s) failed. '
            "Please review the results."
        )

    st.download_button(
        label="📥 Download Quality Report (CSV)",
        data=__import__("pandas").DataFrame(
            report["results"]
        ).to_csv(index=False),
        file_name="dell_ai_quality_report.csv",
        mime="text/csv",
        use_container_width=True
    )

else:

    st.info(
        "Click Run AI Quality Tests to evaluate "
        "your SmartSales AI system."
    )



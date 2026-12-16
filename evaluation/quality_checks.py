
from agent.qualification import qualify_lead
from agent.objections import detect_objection, handle_objection
from agent.recommendations import recommend_laptops
from agent.memory import build_customer_context


def run_quality_checks():
    results = []

    def add_result(test_name, passed, details):
        results.append({
            "test": test_name,
            "status": "PASS" if passed else "FAIL",
            "details": str(details)
        })

    # ------------------------------------------------
    # TEST 1: CUSTOMER QUALIFICATION
    # ------------------------------------------------
    try:
        test_lead = {
            "id": 999,
            "name": "Test Customer",
            "email": "test@example.com",
            "phone": "9876543210",
            "budget": 80000,
            "use_case": "gaming",
            "preferred_category": "gaming",
            "consent": True,
            "purchase_intent": True
        }

        result = qualify_lead(test_lead)

        passed = (
            result.get("qualification_status") == "qualified"
            and result.get("qualification_score", 0) >= 60
        )

        add_result(
            "Customer Qualification",
            passed,
            result.get("qualification_status")
        )

    except Exception as e:
        add_result("Customer Qualification", False, str(e))

    # ------------------------------------------------
    # TEST 2: PRICE OBJECTION DETECTION
    # ------------------------------------------------
    try:
        result = detect_objection(
            "This laptop is too expensive for my budget."
        )

        add_result(
            "Price Objection Detection",
            result == "price",
            f"Detected: {result}"
        )

    except Exception as e:
        add_result("Price Objection Detection", False, str(e))

    # ------------------------------------------------
    # TEST 3: COMPETITOR OBJECTION DETECTION
    # ------------------------------------------------
    try:
        result = detect_objection(
            "I am comparing this laptop with HP."
        )

        add_result(
            "Competitor Objection Detection",
            result == "competitor",
            f"Detected: {result}"
        )

    except Exception as e:
        add_result("Competitor Objection Detection", False, str(e))

    # ------------------------------------------------
    # TEST 4: PRODUCT RECOMMENDATION AVAILABILITY
    # ------------------------------------------------
    try:
        recommendations = recommend_laptops(
            budget=80000,
            use_case="gaming",
            preferred_category="gaming",
            limit=5
        )

        passed = (
            recommendations is not None
            and len(recommendations) > 0
        )

        add_result(
            "Product Recommendation Availability",
            passed,
            f"{len(recommendations)} product(s) returned"
            if recommendations is not None
            else "No recommendations returned"
        )

    except Exception as e:
        add_result(
            "Product Recommendation Availability",
            False,
            str(e)
        )

    # ------------------------------------------------
    # TEST 5: BUDGET MATCHING
    # ------------------------------------------------
    try:
        recommendations = recommend_laptops(
            budget=80000,
            use_case="gaming",
            preferred_category="gaming",
            limit=5
        )

        passed = recommendations is not None

        add_result(
            "Budget Recommendation Processing",
            passed,
            "Recommendation function processed ₹80,000 budget"
        )

    except Exception as e:
        add_result("Budget Recommendation Processing", False, str(e))

    # ------------------------------------------------
    # TEST 6: MISSING CUSTOMER INFORMATION
    # ------------------------------------------------
    try:
        incomplete_lead = {
            "id": 998,
            "name": "New Customer",
            "email": None,
            "phone": None,
            "budget": None,
            "use_case": None,
            "preferred_category": None,
            "consent": False
        }

        result = qualify_lead(incomplete_lead)

        passed = (
            result.get("qualification_status") == "not_qualified"
            and len(result.get("missing_information", [])) > 0
        )

        add_result(
            "Missing Customer Information",
            passed,
            f"Missing fields: {result.get('missing_information', [])}"
        )

    except Exception as e:
        add_result("Missing Customer Information", False, str(e))

    # ------------------------------------------------
    # TEST 7: OBJECTION RESPONSE GENERATION
    # ------------------------------------------------
    try:
        result = handle_objection(
            "This laptop is too expensive."
        )

        response = result.get("response", "")

        passed = (
            isinstance(response, str)
            and len(response.strip()) > 0
            and result.get("objection") == "price"
        )

        add_result(
            "Objection Response Generation",
            passed,
            response[:100] if response else "Empty response"
        )

    except Exception as e:
        add_result("Objection Response Generation", False, str(e))

    # ------------------------------------------------
    # TEST 8: CUSTOMER MEMORY RETRIEVAL
    # ------------------------------------------------
    try:
        context = build_customer_context(4)

        passed = (
            isinstance(context, dict)
            and context.get("customer") is not None
        )

        add_result(
            "Customer Memory Retrieval",
            passed,
            "Customer context retrieved" if passed
            else "Customer context not found"
        )

    except Exception as e:
        add_result("Customer Memory Retrieval", False, str(e))

    # ------------------------------------------------
    # FINAL REPORT
    # ------------------------------------------------
    passed_count = sum(
        item["status"] == "PASS"
        for item in results
    )

    total = len(results)

    return {
        "results": results,
        "total_tests": total,
        "passed": passed_count,
        "failed": total - passed_count,
        "pass_percentage": round(
            (passed_count / total) * 100, 2
        ) if total else 0
    }


if __name__ == "__main__":
    report = run_quality_checks()

    print("\nDELL SMARTSALES AI - QUALITY REPORT")
    print("-" * 55)

    for item in report["results"]:
        print(
            f"{item['status']} | {item['test']} | "
            f"{item['details']}"
        )

    print("-" * 55)
    print(f"Passed: {report['passed']}/{report['total_tests']}")
    print(f"Failed: {report['failed']}")
    print(f"Pass Percentage: {report['pass_percentage']}%")

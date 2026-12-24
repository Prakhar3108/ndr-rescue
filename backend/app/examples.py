"""Customers for the desk of the public demo. The free host forgets everything when it sleeps, and a visitor should still
find a desk with work on it. These are real conversations with our own sandbox shipments, and the console marks them as examples."""

N, A, F, C, R = "CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "FUTURE_DELIVERY_REQUESTED", "COD_NOT_READY", "CUSTOMER_REFUSED"

EXAMPLES: list[tuple[str, str, str, list[str]]] = [  # why it failed, language in the TMS, name, what the customer says
    (N, "en", "Neha Gupta", ["I already got this parcel yesterday. Why are you writing?"]),
    (R, "hi", "Fatima Sheikh", ["पार्सल टूटा हुआ था"]),
    (N, "hi", "Ravi Kumar", ["kal nahi, parso shaam ko aana", "haan"]),
    (F, "ta", "Lakshmi Iyer", ["நாளை காலை வாங்க", "ஆம்"]),
    (N, "en", "Anjali Rao", ["Can I talk to a person please?"]),
    (A, "hi", "Meera Nair", ["मकान नंबर 12, गांधी नगर, शिव मंदिर के सामने, 800012", "हाँ", "कल सुबह", "हाँ"]),
    (R, "en", "Arjun Reddy", ["I did not refuse it! Nobody came. Bring it tomorrow evening", "yes"]),
    (C, "hi", "Imran Khan", ["UPI link bhej do", "haan", "kal subah", "haan"]),
    (R, "en", "Priya Sharma", ["Wrong colour, take it back", "yes"]),
    (C, "ta", "Divya Menon", []),
    (N, "hi", "Suresh Patel", []),
    (N, "en", "Vikram Singh", ["STOP"]),
]

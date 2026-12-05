"""Recorded order facts and visual answers for the ClaimMate classroom demo."""

BASE_ORDER = {"sku": "CER-102", "sku_description": "Handmade blue ceramic cup, 300 ml",
              "currency": "USD", "delivered": True, "paid": True, "eligible": True,
              "line_count": 1, "order_total_cents": 2400, "line_paid_cents": 2400,
              "remaining_refundable_cents": 2400, "prior_remedy": "none"}


def d1(has_photo=.99, has_damage=.96, matches_sku=.93, sev=None, review=.03,
       box=None, model="d1.2"):
    sev = sev or {"shattered": .91, "chipped": .05, "box_only": .02,
                  "intact": .01, "unclear": .01}
    box = box if box is not None else {"type": "box", "confidence": .94,
                                       "box": {"top": .22, "bottom": .71,
                                               "left": .30, "right": .78}}
    return {"model": model, "mode": "fixture", "answers": {
        "has_photo": {"type": "noul", "noul": has_photo},
        "has_damage": {"type": "noul", "noul": has_damage},
        "matches_sku": {"type": "noul", "noul": matches_sku},
        "severity": {"type": "choice", "choice": max(sev, key=sev.get),
                     "confidence": None, "probabilities": sev},
        "damage_box": box,
        "review_signal": {"type": "noul", "noul": review}}}


def chipped_answers():
    return d1(has_damage=.88, matches_sku=.95, review=.02,
              sev={"shattered": .14, "chipped": .68, "box_only": .03, "intact": .10, "unclear": .05},
              box={"type": "box", "confidence": .91,
                   "box": {"top": .08, "bottom": .20, "left": .35, "right": .62}})


def demo_shop():
    return {("ORD-1024", "L1"): BASE_ORDER.copy(),
            ("ORD-1025", "L1"): {**BASE_ORDER.copy(), "order_total_cents": 2800,
                                 "line_paid_cents": 2800, "remaining_refundable_cents": 2800}}

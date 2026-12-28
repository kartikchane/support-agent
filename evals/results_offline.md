# Results on 55 test questions (offline mode)

| Measure | Score |
|---|---|
| Overall correct | 73% (40/55) |
| Right section in top 3 | 90% (36/40) |
| Answerable questions answered correctly | 62% (25/40) |
| Unanswerable questions refused | 100% (15/15) |
| Median response time | 0.0 ms |
| Average tokens per question | 0 |

## Failures

- **Can I send back a shirt after two weeks?** (expected: returns#return-window)  
  Got: I don't know. I couldn't find this in the store policies, so please contact support.
- **Are cosmetics returnable?** (expected: returns#items-that-cannot-be-returned)  
  Got: I don't know. I couldn't find this in the store policies, so please contact support.
- **Do I need the original packaging to return something?** (expected: returns#condition-of-returned-items)  
  Got: I don't know. I couldn't find this in the store policies, so please contact support.
- **What happens if a returned item looks used?** (expected: returns#condition-of-returned-items)  
  Got: I don't know. I couldn't find this in the store policies, so please contact support.
- **When does the refund process begin?** (expected: refunds#refund-time)  
  Got: I don't know. I couldn't find this in the store policies, so please contact support.
- **I paid cash. How do I get my money back?** (expected: refunds#refunds-for-cash-on-delivery-orders)  
  Got: I don't know. I couldn't find this in the store policies, so please contact support.
- **Do I get the delivery fee back if the product was defective?** (expected: refunds#refund-of-shipping-charges)  
  Got: I don't know. I couldn't find this in the store policies, so please contact support.
- **What do I need to share if my refund is late?** (expected: refunds#late-refunds)  
  Got: I don't know. I couldn't find this in the store policies, so please contact support.
- **How fast is express delivery?** (expected: shipping#delivery-time)  
  Got: I don't know. I couldn't find this in the store policies, so please contact support.
- **When will my parcel reach me?** (expected: shipping#delivery-time)  
  Got: I don't know. I couldn't find this in the store policies, so please contact support.
- **What order value gets free shipping?** (expected: shipping#shipping-charges)  
  Got: I don't know. I couldn't find this in the store policies, so please contact support.
- **What is the minimum order for EMI?** (expected: payments#emi)  
  Got: I don't know. I couldn't find this in the store policies, so please contact support.
- **Is there a cancellation fee?** (expected: orders#cancelling-an-order)  
  Got: I don't know. I couldn't find this in the store policies, so please contact support.
- **I typed the wrong house number in my address** (expected: orders#changing-the-delivery-address)  
  Got: I don't know. I couldn't find this in the store policies, so please contact support.
- **I received the wrong product** (expected: orders#damaged-or-wrong-items)  
  Got: I don't know. I couldn't find this in the store policies, so please contact support.

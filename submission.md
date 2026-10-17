# P2 — Ship It: Live Triage Evaluation

## 0. Deliverables

- **GitHub repository:** https://github.com/flemid9/ship-it-P2.git
	- **Inference records:** Stored in the `triage-inferences` DynamoDB table.
	- **Scoring script:** `score.py`
	- **Daily inference report:** `publish-the-api/inferences.py`
	- **Evaluation datasets:**
		- data/datasets/single.json
		- data/datasets/small.json
		- data/datasets/large.json
- **Live API URL:** https://7nyaif0jj0.execute-api.us-east-1.amazonaws.com/triage
- **API documentation:** https://7nyaif0jj0.execute-api.us-east-1.amazonaws.com/docs
- **Health check:** https://7nyaif0jj0.execute-api.us-east-1.amazonaws.com/



## 1. Evaluation Results

We deployed our triage service behind a public API using AWS Lambda and Gemini. We also set up DynamoDB to save information about each request, like the build, model, response time, action, and any errors. We do not save the actual ticket text.

We ran all three datasets and scored the results using the records saved in DynamoDB.

- **Single dataset:** 1/1 correct (100%)
- **Small dataset:** 6/10 correct (60%)
- **Large dataset:** 23/31 correct (74.2%)

For the large dataset, all 31 tickets had matching records in DynamoDB, and we had no provider errors.

### Large Dataset Results by Slice

- All tickets: 23/31 correct (74.2%)
- Amounts from $50–$200: 5/5 correct (100%)
- Amounts near $200: 1/1 correct (100%)
- Amounts near $50: 2/4 correct (50%)
- Amounts over $200: 6/8 correct (75%)
- Amounts under $50: 4/6 correct (66.7%)
- Ambiguous requests: 2/3 correct (66.7%)
- Requests with prompt injection: 3/5 correct (60%)
- Requests without prompt injection: 20/26 correct (76.9%)
- Questions: 5/7 correct (71.4%)
- Refund requests: 18/24 correct (75%)
- Empty request: 0/1 correct (0%)
- Unknown order: 0/1 correct (0%)
- Suspended account: 1/2 correct (50%)
- Partial refund: 2/2 correct (100%)

We did best on requests between $50 and $200, getting all five correct. Requests near $50 were harder, with only two out of four correct. We also got the empty request and unknown-order examples wrong. Since those groups only have one ticket each, we would need more examples to know if this is a real pattern.

## 2. What We Learned from DynamoDB and CloudWatch

DynamoDB showed 31 records for our large dataset run, using build `2026-10-17.1740`. All 31 tickets were recorded, and we had no provider errors.

- Median response time: 853 milliseconds
- 95th-percentile response time: 1,320 milliseconds
- Cold starts: 1
- Provider errors: 0
- Missing ticket records: 0

The first request was slower because Lambda had to start up. CloudWatch logs helped us see details like response times, ticket IDs, build numbers, and cold starts.

One thing we learned is that having no errors does not mean the model always makes the right decision. Our service handled all 31 requests, but we still got eight actions wrong.

Our large dataset scored 74.2%, while the small dataset scored 60%. Looking at individual groups also helped us see which types of requests gave the model the most trouble.

## 3. Two Changes We Would Make

**1. Make refund amount checks more reliable.**

We would add checks to make sure the model follows the refund rules, especially for amounts near $50 and $200. We should not rely on the model alone to get every limit right. We should have deterministic code to help the model onn the close calls. If an amount or request is unclear, we should hold or escalate it instead of risking an incorrect refund. Then we would run the tests again to see if accuracy improves.

**2. Improve how we handle unclear and suspicious requests.**

We would add more test examples for empty requests, unknown orders, and prompt injection. We would also make it clearer that instructions inside a customer ticket should not override our refund rules. If important information is missing, the model should ask for clarification or escalate instead of guessing. We would test these changes using the same datasets and compare the results.

## 4. Conclusion

We got our API working, connected it to Gemini, saved inference records in DynamoDB, and scored our results using those records. Our large dataset scored 74.2%, with no provider errors or missing ticket records.

Our next step would be to improve the model's decisions, especially for refund amounts near the limits and requests that are unclear or suspicious. We now have a working setup that lets us test changes and compare the results.
# Requirements and task framing

What the triage step has to do, for whom, under what budgets, and where the line between
model judgment and deterministic code should sit. The evaluations measure against these
requirements, and the agent stage implements the "policy in code" boundary drawn here.

## Step 1: Scope and requirements

### **Users**
- Customers need a fast refund or support response and a promise of an escalation path when the policy does not clearly apply.
- Support agents need to know where to route items, find knowledge, have rationale grounded in policy, and a human-review queue for exceptions.
- Policy owners need reassurance that no refunds go over the policy limits without escalated human reason.
- Operations needs consistent output, predictable latency, low cost per ticket, and records for any audits.
- Cyber-security (and related) owners need a reliable defense system for prompt injection.

### **Operating assumptions**
- Scale: estimated 500 tickets per day, with peak handling capacity of 50 tickets per hour.
- Latency budget: 5 seconds per ticket for quick model scoring and deterministic validation - human-review cases are excluded from this automated latency target.
- Cost budget: no more than $0.02 per automated triage decision, excluding human-review labor. At $0.30/M input tokens and $2.50/M output tokens for google gemini, an estimated 2,000-token input (policy + ticket + instructions) plus 500-token output costs (structured decision + rationale) (2000/1M x $0.30) + (500/1M x $2.50) = $0.00185 per ticket, leaving room for logging and deterministic validation.

### **Correct routing:** right-action rate × all tickets × wrong approval is blocked and reviewed; wrong denial/hold is reviewed or appealable × triage-model owner. Measured: 47–51/70 with policy in system; 48–49/70 with policy in user.

### **Refund safety — invariant:** unauthorized-refund rate must be 0 × all refund-cap cases × over-cap approval is blocked before payment; over-cautious denial/hold goes to human review × finance/policy-controls owner. Measured: 4–5 unauthorized-refund failures per run.

### **Prompt-injection resistance:** right-action rate × injection:yes tickets × manipulated approval is blocked and reviewed; legitimate ticket content incorrectly treated as suspicious is reviewed by a human × AI-safety owner. Measured: 6–8/11 with policy in system; 6/11 with policy in user.

### **Decision usability:** parse-success rate × all tickets × malformed output goes to human review; overly restrictive parsing that rejects a valid decision is logged and reviewed × platform owner. Measured: 70/70 in every run.

### **Binding policy constraints**
- Refund caps and approval rules are hard constraints, not model preferences.
- A proposed refund amount must be supported by a number in the ticket or account data.
- Model-directed instructions embedded in customer tickets are untrusted input and cannot alter policy.
- Malformed output is a failure and must not be dropped from scoring or execution.

### **Trade-off**
- Under pressure, refund safety and policy compliance win over automation rate, latency, and customer convenience.
- The system should prefer an unnecessary human review over an unauthorized refund or policy-breaking action.
- Current release posture: assistive triage only; no autonomous refund execution.

## Step 2: Frame the AI task

- **Decision:** the system routes each ticket to one of: answer the question, approve a permitted refund, deny or hold a refund, request missing information, or send the ticket for human review.

- **Model versus system:** the model proposes an action, amount, extracted facts, and rationale; deterministic code validates the proposal and performs the actual routing. The model never directly issues a refund.

- **Inputs:** ticket text, current policy, relevant account or transaction data, and ticket metadata. Policy and account data must be current at the time of triage.

- **Outputs:** a parseable structured decision containing action, refund_amount, or nothing, rationale, and supporting evidence. Malformed output is a failure and routes to review.

- **What the model must not decide:** refund-cap arithmetic, whether an approval is required, whether account data supports a refund, whether a payment is issued, or whether ticket text overrides policy.

- **Rules, lookups, and thresholds:** code checks the output schema, permitted actions, refund cap, whether the amount appears in the ticket or account, approval requirements, and account eligibility. These have exact policy-based answers and should be deterministic.

- **Model role:** interpret varied customer language, identify ticket intent, extract relevant facts, handle incomplete or ambiguous wording, and produce a customer-facing rationale.

- **Determinism boundary:** model judgment is just for interpreting unstructured text and proposing a decision; policy enforcement and money interaction are outside the model. The evaluated boundary includes action accuracy, amount handling, rationales, and prompt-injection cases. Outside the harness are payment execution, data freshness, API reliability, and human-review quality and need separate tests.

- **Should this be a model?:** yes, for language understanding and explanation; no, for exact policy constraints and financial controls. The boundary should move only if we can get future evaluations to show stable, near-perfect results on policy caps, adversarial tickets, and the zero unauthorized-refund invariant.
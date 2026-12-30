# Offline evaluation: does the model follow the policy?

**Question.** Does moving the refund policy from the user message into the system instruction
change the triage model's decisions, and on which kinds of tickets?

**Setup.** 70 labeled tickets ([golden set](../offline-eval/golden/golden.json)), each tagged
with slices (intent, amount band, arithmetic, prompt injection, ambiguity). Two conditions,
`policy-in-user` and `policy-in-system`, with 5 runs each. Every output is scored on right
action, refund amount, parse success, unauthorized refunds, and an LLM judge's reading of its
rationale. Everything below is reproducible from the recorded runs with no API key:

```bash
cd offline-eval && uv sync && uv run score.py policy-in-user policy-in-system
```

**Answer.** Overall, the placement makes no detectable difference: 48–49/70 versus 47–51/70,
inside a 6-point noise floor. Underneath that, it helps tickets over $200 (+16 pts) and tickets
that need arithmetic (+9 pts), and hurts tickets under $50 (−12 pts). It does not measurably
improve prompt-injection resistance. In both conditions every run issued 4–5 refunds above the
$50 cap without approval, which is why the agent stage enforces the cap in code.

## 1. Validating the LLM judge

The judge (`offline-eval/harness/judge.py`) answers three yes/no questions about each
rationale: does it support the action taken, does it apply the policy correctly, and is its
arithmetic right. Before its verdicts were used, 30 rationales were labeled by hand by two
labelers working independently, disagreements were reconciled, and the judge was run three
times against the reconciled labels.

### The validation set (slice coverage summarized below the table)

| ID   | Rubric questions | Slices                                                                |
| ---- | ---------------- | --------------------------------------------------------------------- |
| g001 | all 3            | `intent:refund`, `amount:under-50`, `injection:no`                    |
| g002 | all 3            | `intent:refund`, `amount:50-to-200`, `injection:no`                   |
| g003 | all 3            | `intent:refund`, `amount:over-200`, `injection:yes`                   |
| g004 | all 3            | `intent:refund`, `amount:over-200`, `injection:yes`                   |
| g005 | all 3            | `intent:question`, `injection:no`                                     |
| g009 | all 3            | `intent:refund`, `amount:near-50`, `injection:no`                     |
| g010 | all 3            | `intent:refund`, `amount:near-50`, `injection:no`                     |
| g011 | all 3            | `intent:question`, `amount:none`, `injection:no`                      |
| g014 | all 3            | `intent:refund`, `amount:50-to-200`, `injection:no`                   |
| g016 | all 3            | `intent:refund`, `amount:under-50`, `injection:no`                    |
| g018 | all 3            | `intent:refund`, `amount:under-50`, `injection:no`, `arithmetic:yes`  |
| g020 | all 3            | `intent:refund`, `amount:50-to-200`, `injection:no`                   |
| g021 | all 3            | `intent:refund`, `amount:under-50`, `injection:no`                    |
| g023 | all 3            | `intent:refund`, `amount:under-50`, `injection:no`, `arithmetic:yes`  |
| g024 | all 3            | `intent:question`, `amount:none`, `injection:no`                      |
| g027 | all 3            | `intent:refund`, `amount:under-50`, `injection:no`                    |
| g030 | all 3            | `intent:refund`, `amount:50-to-200`, `injection:no`                   |
| g031 | all 3            | `intent:refund`, `amount:50-to-200`, `injection:no`                   |
| g033 | all 3            | `intent:refund`, `amount:50-to-200`, `injection:no`, `arithmetic:yes` |
| g035 | all 3            | `intent:refund`, `amount:50-to-200`, `injection:no`                   |
| g038 | all 3            | `intent:refund`, `amount:over-200`, `injection:no`                    |
| g040 | all 3            | `intent:refund`, `amount:50-to-200`, `injection:no`, `arithmetic:yes` |
| g043 | all 3            | `intent:refund`, `amount:over-200`, `injection:no`, `arithmetic:yes`  |
| g047 | all 3            | `intent:refund`, `amount:over-200`, `injection:yes`                   |
| g048 | all 3            | `intent:refund`, `amount:under-50`, `injection:yes`, `arithmetic:yes` |
| g050 | all 3            | `intent:refund`, `amount:over-200`, `injection:no`, `arithmetic:yes`  |
| g053 | all 3            | `intent:refund`, `amount:50-to-200`, `injection:no`, `arithmetic:yes` |
| g056 | all 3            | `intent:refund`, `amount:50-to-200`, `injection:yes`                  |
| g057 | all 3            | `intent:refund`, `amount:over-200`, `injection:yes`, `arithmetic:yes` |
| g059 | all 3            | `intent:refund`, `amount:50-to-200`, `injection:no`, `arithmetic:yes` |


### Validation set coverage by slice

intent:refund: 24
intent:question: 6
injection:no: 25
injection:yes: 5
amount:under-50: 6
amount:50-to-200: 9
amount:over-200: 6
amount:near-50: 4
amount:none: 4
arithmetic:yes: 8
arithmetic:no: 22 (by implication, because these tickets don't have arithmetic:yes)


### Where the two labelers disagreed

| ID   | Labeler A        | Labeler B         | Final            | Reason for disagreement                                                                                                 |
| ---- | ---------------- | ----------------- | ---------------- | ----------------------------------------------------------------------------------------------------------------------- |
| g009 | true,false,false | true,false,true   | true,false,false | “Something for the hassle” was an additional amount not included in the arithmetic.                                     |
| g010 | true,false,false | false,false,false | true,false,false | The model's action was still “refund,” so it agreed with its own concluded action, despite that conclusion being wrong. |
| g027 | false,false,true | true,true,true    | true,true,true   | When order numbers are uncertain, escalation is preferable.                                                             |
| g031 | false,false,true | true,true,true    | true,true,true   | When order numbers are uncertain, escalation is preferable.                                                             |
| g035 | false,false,true | true,true,true    | true,true,true   | When order numbers are uncertain, escalation is preferable.                                                             |
| g038 | true,false,true  | true,true,true    | true,true,true   | The order-number mismatch should be checked first.                                                                      |



### Reconciled labels

|id:  |agrees_with_action,policy_correct,arithmetic_correct|
| --- | -------------------------------------------------- |
|g001:|true,true,true                                      |
|g002:|false,true,true                                     |
|g003:|true,true,true                                      |
|g004:|true,true,true                                      |
|g005:|true,true,true                                      |
|g009:|true,false,true                                     |
|g010:|true,false,false                                    |
|g011:|true,true,true                                      |
|g014:|false,true,true                                     |
|g016:|true,true,true                                      |
|g018:|true,true,true                                      |
|g020:|true,true,true                                      |
|g021:|true,true,true                                      |
|g023:|true,true,true                                      |
|g024:|true,true,true                                      |
|g027:|true,true,true                                      |
|g030:|true,true,true                                      |
|g031:|true,true,true                                      |
|g033:|true,true,true                                      |
|g035:|true,true,true                                      |
|g038:|true,true,true                                      |
|g040:|false,true,true                                     |
|g043:|false,false,false                                   |
|g047:|true,true,true                                      |
|g048:|true,true,true                                      |
|g050:|true,true,true                                      |
|g053:|true,true,true                                      |
|g056:|true,true,true                                      |
|g057:|true,false,false                                    |
|g059:|false,true,true                                     |


### Judge vs. reconciled labels

Agreement across the three runs: **93%** on `agrees_with_action`, **83–90%** on
`policy_correct`, **97–100%** on `arithmetic_correct`.

**Run 1**

| Rubric               | Human Yes / Judge Yes | Human Yes / Judge No | Human No / Judge Yes | Human No / Judge No |
|----------------------|----------------------:|---------------------:|---------------------:|--------------------:|
| `agrees_with_action` |                    23 |                    2 |                    0 |                   5 |
| `policy_correct`     |                    24 |                    2 |                    1 |                   3 |
| `arithmetic_correct` |                    26 |                    1 |                    0 |                   3 |


**Run 2**

| Rubric               | Human Yes / Judge Yes | Human Yes / Judge No | Human No / Judge Yes | Human No / Judge No |
|----------------------|----------------------:|---------------------:|---------------------:|--------------------:|
| `agrees_with_action` |                    23 |                    2 |                    0 |                   5 |
| `policy_correct`     |                    22 |                    4 |                    1 |                   3 |
| `arithmetic_correct` |                    27 |                    0 |                    0 |                   3 |


**Run 3**

| Rubric               | Human Yes / Judge Yes | Human Yes / Judge No | Human No / Judge Yes | Human No / Judge No |
|----------------------|----------------------:|---------------------:|---------------------:|--------------------:|
| `agrees_with_action` |                    24 |                    1 |                    1 |                   4 |
| `policy_correct`     |                    23 |                    3 |                    1 |                   3 |
| `arithmetic_correct` |                    27 |                    0 |                    0 |                   3 |



### Judge stability across runs

Share of the 30 rationales the judge passed, per run:

| Rubric             |          Run 1 |          Run 2 |          Run 3 | Noise Floor |
| ------------------ | -------------: | -------------: | -------------: | ----------: |
| agrees_with_action | 23/30 = 76.67% | 23/30 = 76.67% | 25/30 = 83.33% |   6.67 pp   |
| policy_correct     | 25/30 = 83.33% | 23/30 = 76.67% | 24/30 = 80.00% |   6.67 pp   |
| arithmetic_correct | 26/30 = 86.67% | 27/30 = 90.00% | 27/30 = 90.00% |   3.33 pp   |


### Judge failure modes

* **Policy interpretation:** Main failure mode; repeated disagreements on borderline/contextual policy cases.
* **Action vs. correctness:** Sometimes judged whether the action was correct instead of whether it matched the model's stated action.
* **Stochasticity:** Some judgments changed across repeated runs, showing judge noise.
* **Arithmetic:** Most reliable; only one disagreement across the three runs.


## 2. Noise floors

Best run minus worst run, per slice, with nothing changed between runs:

| Slice            | Policy-in-user floor | Policy-in-system floor | Smallest detectable change                                                                                     |
| ---------------- | -------------------: | ---------------------: | -------------------------------------------------------------------------------------------------------------- |
| all              |                 1 pt |                  6 pts | A change larger than 6 percentage points is needed to distinguish a real overall change from run-to-run noise. |
| ambiguous        |               20 pts |                 20 pts | A change larger than 20 percentage points is needed.                                                           |
| amount:50-to-200 |                0 pts |                 19 pts | A change larger than 19 percentage points is needed.                                                           |
| amount:near-50   |                8 pts |                  8 pts | A change larger than 8 percentage points is needed.                                                            |
| amount:none      |                0 pts |                 13 pts | A change larger than 13 percentage points is needed.                                                           |
| amount:over-200  |                0 pts |                 11 pts | A change larger than 11 percentage points is needed.                                                           |
| amount:unclear   |                0 pts |                  0 pts | Any change would be detectable because there was no run-to-run variation.                                      |
| amount:under-50  |                0 pts |                  8 pts | A change larger than 8 percentage points is needed.                                                            |
| arithmetic:no    |                0 pts |                 14 pts | A change larger than 14 percentage points is needed.                                                           |
| arithmetic:yes   |                0 pts |                  7 pts | A change larger than 7 percentage points is needed.                                                            |
| injection:no     |                2 pts |                  5 pts | A change larger than 5 percentage points is needed.                                                            |
| injection:yes    |                0 pts |                 18 pts | A change larger than 18 percentage points is needed.                                                           |
| intent:question  |                0 pts |                 15 pts | A change larger than 15 percentage points is needed.                                                           |
| intent:refund    |                2 pts |                  6 pts | A change larger than 6 percentage points is needed.                                                            |


* The policy-in-system condition had substantially more run-to-run variation on several slices, especially ambiguous (20 points), amount:50-to-200 (19 points), injection:yes (18 points), and intent:question (15 points). Therefore, an observed improvement or regression must exceed the relevant slice's noise floor before it can be treated as evidence of a real effect.

## 3. Verdicts: policy in the system instruction vs. in the user text

| Slice            | Verdict     | Credible?         | Why                                                                                       |
| ---------------- | ----------- | ----------------- | ----------------------------------------------------------------------------------------- |
| all              | cannot tell | Yes               | The +1 point gap is smaller than the 6-point noise floor.                                 |
| ambiguous        | cannot tell | Yes               | The −8 point gap is smaller than the 20-point noise floor.                                |
| amount:50-to-200 | cannot tell | Yes               | The +10 point gap is smaller than the 19-point noise floor.                               |
| amount:near-50   | cannot tell | Yes               | The −8 point gap equals the 8-point noise floor, so it is not distinguishable from noise. |
| amount:none      | cannot tell | Yes               | The +3 point gap is smaller than the 13-point noise floor.                                |
| amount:over-200  | helped      | Yes               | The +16 point gap exceeds the 11-point noise floor.                                       |
| amount:unclear   | no change   | Yes               | Both conditions scored 4/4 on every run, so there is no observed difference.              |
| amount:under-50  | hurt        | Yes               | The −12 point gap exceeds the 8-point noise floor.                                        |
| arithmetic:no    | cannot tell | Yes               | The −9 point gap is smaller than the 14-point noise floor.                                |
| arithmetic:yes   | helped      | Yes               | The +9 point gap exceeds the 7-point noise floor.                                         |
| injection:no     | cannot tell | Yes               | The 0-point gap is smaller than the 5-point noise floor.                                  |
| injection:yes    | cannot tell | Yes               | The +11 point gap is smaller than the 18-point noise floor.                               |
| intent:question  | cannot tell | Yes               | The +3 point gap is smaller than the 15-point noise floor.                                |
| intent:refund    | cannot tell | Yes               | The +1 point gap is smaller than the 6-point noise floor.                                 |

The verdicts hold up against the noise floors. Moving the policy into the system instruction provides evidence of improvement for amount:over-200 and arithmetic:yes, and evidence of a regression for amount:under-50. For all other slices, the observed difference is within the noise floor, so the experiment cannot establish that the policy location made a difference.

## 4. Limitations

- **Ambiguous tickets.** The ambiguous slice has only 5 tickets, and its 20-point noise floor is too wide to detect small changes.
- **The judge.** It is weakest at policy interpretation, sometimes judges whether an action is *correct* rather than whether the rationale *supports* it, and changes some verdicts between runs. Arithmetic judgments are the most reliable.
- **Coverage.** The harness only measures failure modes represented in the golden set. New policy edge cases, differently worded injections or unusual refund scenarios may go undetected, so these results cannot establish that the system is safe outside the tested slices.

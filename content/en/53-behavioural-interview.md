---
number: 53
title: "The behavioural interview"
part: H
core: "They are not asking whether you are a good person. They want one real example, what you did yourself, and what changed."
ideas:
- "Prepare **eight stories** and reuse them for many questions."
- "Most of the answer is what **you** did. Say \"I\", not only \"we\"."
- "End with a result, in numbers if you have them, and what you learned."
- "Never invent a story: the follow-up questions will find it."
quiz:
- q: "What does STAR mean, and how long is each part?"
  a: "Situation and Task: about 20 seconds together. Action: about 60–70 seconds, the most important part. Result: about 20 seconds, including what you learned. Two minutes in total."
- q: "How do you answer \"Tell me about a failure\"?"
  a: "Choose a real one where you were partly responsible. Say what you did wrong, how you repaired it, and what you do differently since then, with an example. Do not choose a hidden strength such as \"I work too hard\"."
sources:
- title: 'Google SRE Book: Postmortem Culture'
  url: https://sre.google/sre-book/postmortem-culture/
---

All examples here are invented, to show the form. Use your own.

### 53.1 The form of an answer: STAR

```
 Situation   where, when, what was at stake            ─┐ 20 s
 Task        what YOU were responsible for             ─┘
 Action      what you did, step by step, and WHY        ── 60–70 s
 Result      what changed (a number), what you learned  ── 20 s
```

**Weak:** "We had a performance problem and we optimised the database, and it got better."

**Strong:** "Search took 3 seconds at noon and support received complaints every day. I was asked to find out why. I looked at the slow query log and saw one query that read the whole table. I had two options: a cache or an index. I chose the index, because the data changes every minute. I tested it on a copy of production, created it with `CONCURRENTLY`, and added an alert. p95 went from 3 seconds to 200 ms and the complaints stopped. Since then I check the plan of every new query in code review."

The strong one has a choice, a reason, a check and a number.

### 53.2 Eight stories to prepare

| Story | Also answers |
| --- | --- |
| The technical problem you are proudest of | hardest bug, deep knowledge, proud moment |
| A mistake you made in production | failure, honesty, learning |
| A disagreement with a colleague or manager | conflict, communication |
| A deadline you could not meet | priorities, saying no, planning |
| Something you improved without being asked | initiative, ownership |
| Something you learned fast | new technology, unclear situation |
| Helping or teaching somebody | teamwork, leadership |
| A decision with too little information | risk, judgement |

Write five short lines for each one, not a full text: a learned text sounds learned. Say each out loud with a clock.

### 53.3 "Tell me about yourself"

Ninety seconds: **now** (role, product, your part) → **before** (one or two steps that matter for this job) → **next** (why this company). Do not read your CV aloud.

> "I am a backend developer with four years of Java. At the moment I work on the order service of an online shop, mostly Spring and Kafka, and I look after the payment part. Before that I built internal tools, where I learned to talk with people who are not developers. I am looking for a system with more traffic, and your article about moving to events is why I applied."

### 53.4 Difficult questions

- **"Why are you leaving?"** Say what you are looking for, not what is bad. Never speak badly of a colleague.
- **"Your weakness?"** A real one, and what you do about it: "I used to start coding too early. Now I write ten lines of plan first and show them to somebody."
- **"A conflict?"** Show that you understood the other side, used facts (a small test, numbers), and supported the decision even when it was not yours.
- **"You have no experience with X."** "That is right. I have used Y, which solves the same problem. The difference, as I understand it, is… I would begin with…"
- **You do not know the answer.** Say so, then think aloud: "I have not used it. I would expect… and I would check it by…"

### 53.5 Questions to ask them

Choose three. They also help you decide.

1. What would you want the new person to have done after three months?
2. How does a change get from a laptop to production, and how long does it take?
3. What was the last serious incident, and what changed afterwards?
4. Which part of the system would you most like to rewrite?
5. How are decisions made when two engineers disagree?

### 53.6 Salary

- Look up the range for your role and city before the first call.
- If asked early: "I would like to understand the role first. Which range is planned?" If you must say a number, give a range whose **lower end** you would accept.
- Look at the whole offer: base, bonus, insurance, days off, remote work, trial period.
- Ask for time to think, and for the offer in writing. Do not resign before you have signed.

### 53.7 The last day before

- Say four stories out loud
- Read the job description again and match each requirement to an example
- Try the product, and read one technical article by the company
- Test camera, microphone and screen sharing
- Sleep instead of learning a new topic

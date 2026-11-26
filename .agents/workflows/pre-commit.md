---
description:
---

# 🚀 Antigravity Pre-Commit Workflow

**Description:**
A rigorous, multi-phase review protocol designed to be executed prior to any code commit. This workflow ensures that no bugs, performance bottlenecks, security flaws, or messy code make it into the Staged Changes. 

---

## 🛑 PHASE 1: The Bug Scrub (Reliability Check)
*Goal: Ensure the code executes flawlessly under all conditions.*

- [ ] **Functionality Check:** Does the code actually do what it is supposed to do according to the business requirements? Are there any logical bugs in the core features?
- [ ] **Edge Case Analysis:** Have you tested extreme inputs, empty states, negative numbers, or exceptionally large payloads?
- [ ] **Null/Undefined Handling:** Are there safeguards against null references, missing properties, or undefined variables?
- [ ] **Type & Boundary Checks:** Are types strictly enforced? Are array indices and loops within safe boundaries?
- [ ] **Error Catching:** Are `try/catch` blocks (or language equivalents) appropriately placed? Do errors fail gracefully and log properly without crashing the application?
- [ ] **State Side-Effects:** Does this code unintentionally mutate global states or alter variables outside its intended scope?

## ⚡ PHASE 2: The Performance Profiler (Optimization Check)
*Goal: Ensure maximum speed and minimal resource consumption.*

- [ ] **Algorithmic Efficiency:** Is there any nested looping ($O(N^2)$ or worse) that can be optimized using hash maps or better data structures?
- [ ] **Memory Leaks:** Are event listeners, subscriptions, or open connections properly closed and disposed of?
- [ ] **Redundant Computations:** Are expensive function calls cached or memoized? Are you calculating the same value twice?
- [ ] **Query Optimization:** Are all database calls strictly retrieving *only* needed fields? Are N+1 query loops eliminated? Are appropriate indexes being utilized?
- [ ] **Payload Size:** If sending data over a network, is the payload as lightweight as possible?

## 🔒 PHASE 3: The Security Audit (Vulnerability Check)
*Goal: Lock down the code against malicious actors and accidental leaks.*

- [ ] **Injection Prevention:** Are all SQL queries parameterized? Are command-line executions properly escaped?
- [ ] **Input Sanitization:** Is every piece of user-supplied data (forms, URL params, headers) strictly validated and sanitized before processing?
- [ ] **Secret Management:** Are there ANY hardcoded API keys, passwords, or tokens in this commit? (If yes, move them to `.env` immediately).
- [ ] **Access Control:** Does this code enforce the Principle of Least Privilege? Does it verify user authorization before granting access to the resource?
- [ ] **XSS / CSRF:** If rendering to a UI, is user data safely encoded to prevent Cross-Site Scripting? Are form submissions protected by anti-CSRF tokens?

## 💎 PHASE 4: The Improvement Pass (Maintainability Check)
*Goal: Ensure the code is readable, modular, and a joy for other developers to read.*

- [ ] **Naming Conventions:** Are variables and functions named clearly enough that they describe *exactly* what they do without needing a comment?
- [ ] **DRY (Don't Repeat Yourself):** Is there duplicated logic that should be abstracted into a reusable function or utility?
- [ ] **Single Responsibility Principle:** Does every function or class do exactly *one* thing? If a function is too long, break it down.
- [ ] **Meaningful Comments:** Are comments explaining the *why* behind complex business logic, rather than just stating *what* the code does?
- [ ] **Dead Code Elimination:** Have all `console.log()` statements, commented-out legacy code, and unused variables been removed?

## 🧪 PHASE 5: The Final Verification
*Goal: Prove it works.*

- [ ] **Unit Tests Passed:** Do all existing and newly written unit tests pass successfully?
- [ ] **Build Check:** Does the application compile/build locally without any warnings or errors?

---
**Verdict:** If all boxes can be confidently checked, the code has achieved **Antigravity** status and is cleared for commit.
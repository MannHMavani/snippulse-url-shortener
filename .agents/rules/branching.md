---
trigger: always_on
---

# 🌿 Git Branch Naming Conventions & Workflow Rules

**Description:**
Mandatory Git branching conventions and workflow standards. All team members and AI assistants must follow these naming structures when creating, switching to, or referencing branches to maintain a clean, organized, and predictable repository history.

---

## 📌 General Branch Naming Structure

Branch names follow a standard prefixed format:

```text
<type>/<ticket-number>-<short-description>
```
* **With Ticket Number:** `<type>/<ticket-number>-<short-description>` (e.g., `feature/bayb-51-user-authentication`)
* **Without Ticket Number:** `<type>/<short-task-description>` (e.g., `feature/user-authentication`)
* **Release Branches:** `release/<version>` (e.g., `release/1.0.0`)

---

## 🏷️ Branch Types & Conventions

| # | Type | Description | Convention | Example |
|---|------|-------------|------------|---------|
| 1 | **Feature** | Developing new features | `feature/<ticket-number>-<short-description>` | `feature/1234-user-authentication`<br>`feature/bayb-51-user-authentication` |
| 2 | **Bug Fix** | Fixing bugs or issues | `fix/<issue-number>-<short-description>` | `fix/5678-fix-login-error`<br>`fix/bayb-12-fix-login-error` |
| 3 | **Improvement** | Enhancing or improving existing features/code | `improvement/<ticket-number>-<short-description>` | `improvement/2345-enhance-search-functionality` |
| 4 | **Refactor** | Code refactoring without changing functionality | `refactor/<ticket-number>-<short-description>` | `refactor/3456-optimize-database-calls` |
| 5 | **Design** | UI/UX design updates and styling changes | `design/<ticket-number>-<short-description>` | `design/4567-update-login-page-ui` |
| 6 | **Hotfix** | Urgent production fixes needing immediate release | `hotfix/<issue-number>-<short-description>` | `hotfix/6789-patch-security-vulnerability` |
| 7 | **Documentation** | Updates or additions to documentation | `docs/<ticket-number>-<short-description>` | `docs/7890-add-api-documentation` |
| 8 | **Testing** | Setting up, fixing, or updating test suites | `test/<ticket-number>-<short-description>` | `test/8901-add-unit-tests-for-auth` |
| 9 | **Chore** | Minor routine tasks and maintenance work | `chore/<ticket-number>-<short-description>` | `chore/9012-update-dependencies` |
| 10 | **Release** | Preparing a new production release | `release/<version>` | `release/1.0.0` |
| 11 | **Experimental** | Experimental features or testing proof-of-concepts | `experiment/<ticket-number>-<short-description>` | `experiment/1234-new-algorithm` |
| 12 | **Configuration** | Infrastructure, CI/CD, or environment config changes | `config/<ticket-number>-<short-description>` | `config/4568-update-docker-setup` |

---

## 💡 Best Practices & Naming Guidelines

1. **Use Ticket Numbers When Available:**
   - Always include the ticket or issue key (e.g., Jira key `bayb-51` or number `1234`).
   - If no ticket exists, use a concise, descriptive task name: `<type>/<short-task-description>`.
2. **Kebab-Case with Hyphens:**
   - Use lowercase characters and separate words with hyphens (`-`).
   - Do not use underscores (`_`), spaces, or camelCase in branch names.
3. **Keep It Short & Descriptive:**
   - Aim for 2–4 descriptive words in the summary portion to explain the branch's exact purpose.
   - Avoid vague names like `feature/updates` or `fix/bug`.
4. **Consistent Prefixes:**
   - Always use the exact prefixes defined above to ensure automated tooling, CI pipelines, and colleagues can instantly identify the branch purpose.
5. **No Special Characters:**
   - Avoid characters like `@`, `:`, `~`, `^`, `?`, `*`, `[`, `\`, or consecutive slashes (`//`).

---

## 🚀 Example Workflow Commands

### Creating a New Feature Branch
```bash
# With issue tracker ticket
git checkout -b feature/bayb-51-user-authentication
# or using git switch
git switch -c feature/bayb-51-user-authentication
```

### Creating a Bug Fix Branch
```bash
# With issue tracker ticket
git checkout -b fix/bayb-12-fix-login-error
# or using git switch
git switch -c fix/bayb-12-fix-login-error
```

### Creating a Release Branch
```bash
git checkout -b release/1.0.0
# or using git switch
git switch -c release/1.0.0
```

---

> Let's keep our branch names tidy and follow these guidelines together — every team member in harmony!

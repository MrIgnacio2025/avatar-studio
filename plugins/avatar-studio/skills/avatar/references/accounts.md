# Accounts: every person uses THEIR accounts, at full power

The plugin carries **no credentials**. Every tool runs with the account of the person using Claude on that computer. Run this check during setup, and whenever someone asks "which account are you using?".

| Tool | How each person connects their own account (all clicks) | How you check it | Full power means |
|---|---|---|---|
| **Higgsfield (CLI)** | Claude runs `higgsfield auth login`; they click **Authorize** while signed in to **their** Higgsfield. Then they pick the workspace in your question. | `studio.py doctor` → `higgsfield_account` (email, plan, credits) + `higgsfield_workspaces` | The team's **paid workspace**. If only `free` shows up, the owner must invite them to the team workspace (higgsfield.ai › workspace settings › invite members: unverified path; ask the owner). Then `higgsfield workspace set <id>`. |
| **Higgsfield (connector)** | Comes inside the plugin. On first use Claude shows "Higgsfield needs authentication": **Connect** → sign in with their account. | the tools appear in the session | Same paid workspace |
| **Google Drive (files)** | Google Drive for desktop installed and signed in with their Google account. The team folder is shared with them, and they **Add shortcut** to My Drive. | `studio.py drive-roots` + `find-folder "<team folder>"` | Write access to the team folder |
| **Google Drive (connector)** | claude.ai › **Customize › Connectors** › Google Drive › **Connect** with their Google account | `search_files` works | Reads the HOUSE RULES Doc |
| **Figma** | claude.ai › **Customize › Connectors** › Figma › **Connect** with the Figma account that has the **paid seat** | `whoami` → plan + seat | A **Full** or **Dev** seat on the annual team plan. A **View** seat can only read; ask the Figma admin to upgrade the seat, or connect the paid account. |
| **Gamma / Canva / Adobe** (optional) | claude.ai › Customize › Connectors › Connect | the tools appear | Their paid plans |
| **Pinterest / Instagram / TikTok / X** | No connector needed: links are analysed by download, or in **their** Chrome (Claude in Chrome) where they are already logged in | — | They never give passwords to Claude |

## Rules

- Never ask for or type a password, token or card. The person logs in on the official page and clicks Authorize.
- Before spending credits, say which account and workspace will pay: "Using Higgsfield workspace *Studio Team* (annual, 2,340 credits)".
- If the connected account is a free or view-only one, warn **once** and say exactly where to fix it. Then continue with what works (prompt pack, local montage).

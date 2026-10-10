# Privacy · Avatar Studio

Avatar Studio runs on your computer, inside Claude, with your own accounts. YucaProject runs no server and collects nothing.

- **Where your data lives:** in a folder you choose (usually in your Google Drive) and in `~/.avatar-studio/` on your computer:
  run logs, prompts, generated files, projects, time entries and settings. Nothing is sent to YucaProject.
- **What leaves your computer, and to whom:**
  - **Higgsfield**, through your own Higgsfield login: the prompts and the reference images you choose to send, so that it can
    generate images and videos. This happens only when you approve a generation. The quote calls send no images.
  - **Links you ask it to analyze** (Instagram, TikTok, X, YouTube, Pinterest) are downloaded from those sites for analysis on
    your computer.
  - **Connectors you enable in Claude** (Google Drive, Figma, Gamma…) are used with your own credentials when you ask for them.
  - **The optional live console** (a Claude artifact) reads the console data file from your Google Drive through your Google
    Drive connector, and can write request and rule files to your team folder. It stores no data of its own.
- **Credentials:** the plugin stores no passwords, API keys or tokens. Logins happen in the official Higgsfield, Google and Claude flows.
- **Deleting data:** delete the team folder and `~/.avatar-studio/`. The plugin itself never deletes files.

Questions: open an issue at https://github.com/MrIgnacio2025/avatar-studio/issues

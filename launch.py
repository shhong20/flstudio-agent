"""One request per child process. Never start a network listener."""
from pathlib import Path
import re
import sys

def settings():
    import tkinter as tk
    import keyring
    from tkinter import ttk
    window = tk.Tk()
    window.title("Studio Agent | API 키 · API keys")
    provider = tk.StringVar(value="openai")
    label = tk.StringVar(value="OS 자격 증명 저장소 · OS credential store")
    ttk.Combobox(window, textvariable=provider, values=["openai", "anthropic"],
                 state="readonly").pack(pady=8)
    field = ttk.Entry(window, show="*", width=42)
    field.pack(padx=18)
    def update(remove=False):
        try:
            if remove:
                keyring.delete_password("StudioAgent", provider.get())
            elif field.get().strip():
                keyring.set_password("StudioAgent", provider.get(), field.get().strip())
            else:
                label.set("키 입력 필요 · Enter a key first")
                return
            label.set("삭제됨 · Removed" if remove else "저장됨 · Saved")
        except Exception:
            label.set("Credential store unavailable or key missing")
        finally:
            field.delete(0, "end")
    ttk.Button(window, text="저장 · Save", command=update).pack(pady=6)
    ttk.Button(window, text="삭제 · Remove", command=lambda: update(True)).pack()
    ttk.Label(window, textvariable=label).pack(pady=10)
    window.mainloop()

if __name__ == "__main__":
    if not getattr(sys,"frozen",False):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
    else:
        import certifi
        import os
        os.environ.setdefault("SSL_CERT_FILE",certifi.where())
    action = sys.argv[1]
    if action == "--install" and getattr(sys,"frozen",False):
        from rc_install import install
        install()
    elif action == "--self-test":
        import conductor, mix, studio, score, mastering, workstation, keyring, mcp
        print("Studio Agent runtime OK")
    elif action == "settings":
        settings()
    elif re.fullmatch("[0-9a-f]{32}", action):
        from studio import INBOX, process
        process(INBOX / (action + ".request"), {}, plugin=True)

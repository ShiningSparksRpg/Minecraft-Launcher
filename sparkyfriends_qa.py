"""Standalone closed QA application. No launcher updater or production services."""
import argparse
import tempfile
import threading
from pathlib import Path
import customtkinter as ctk
from social_api.store import SocialStore
from social_api.http_api import make_server
from sparkyfriends_ui import FriendsWindow

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--qa",action="store_true")
    args=parser.parse_args()
    qa_passed=False
    with tempfile.TemporaryDirectory(prefix="sparkyfriends-qa-") as directory:
        store=SocialStore(Path(directory)/"qa.db")
        server=make_server(store)
        worker=threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        root=None
        try:
            root=ctk.CTk()
            root.withdraw()
            window=FriendsWindow(root,port=server.server_port)
            window.protocol("WM_DELETE_WINDOW",root.quit)
            if args.qa:
                root.update()
                assert window.title()=="SparkyFriends"
                credentials={"nick":"QA_Fox","password":"synthetic-qa-password"}
                def check_profile(result):
                    nonlocal qa_passed
                    if result["data"]["nick"]=="QA_Fox" and not result["data"]["discoverable"]:
                        qa_passed=True
                    root.quit()
                def login_done(result):
                    window.token=result["token"]
                    window.request_async("/me",None,check_profile)
                def registered(result):
                    window.request_async("/login",credentials,login_done)
                window.request_async("/register",credentials,registered)
                root.after(15000,root.quit)
            root.mainloop()
        finally:
            if root is not None:
                for callback in root.tk.splitlist(root.tk.call("after","info")):
                    root.after_cancel(callback)
                root.destroy()
            server.shutdown()
            server.server_close()
            worker.join(5)
    if args.qa and not qa_passed:
        raise SystemExit(1)

if __name__=="__main__":
    main()

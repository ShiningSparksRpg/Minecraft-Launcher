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
                assert window.api("/health")["service"]=="SparkyFriends"
                root.after(250,root.quit)
            root.mainloop()
        finally:
            if root is not None:
                root.destroy()
            server.shutdown()
            server.server_close()
            worker.join(5)

if __name__=="__main__":
    main()

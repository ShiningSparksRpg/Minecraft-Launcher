"""Exercise real Tk widgets at the launcher's minimum and normal dimensions."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import time
from unittest.mock import patch, Mock
import customtkinter as ctk
from PIL import Image
from tab_main import MainAndAddonsTabs

def settle(root):
    for _ in range(15):
        root.update_idletasks()
        root.update()
        time.sleep(0.015)

def main():
    ctk.set_appearance_mode("light")
    ctk.set_widget_scaling(1)
    ctk.set_window_scaling(1)
    root=ctk.CTk()
    root.config_data={}
    root.show_tab=Mock()
    root.geometry("1000x680")
    root.grid_columnconfigure(1,weight=1)
    root.grid_rowconfigure(1,weight=1)
    ctk.CTkFrame(root,width=184).grid(row=0,column=0,rowspan=3,sticky="nsew")
    ctk.CTkFrame(root,height=72).grid(row=0,column=1,sticky="ew")
    ctk.CTkFrame(root,height=138).grid(row=2,column=1,sticky="ew")
    parent=ctk.CTkFrame(root)
    parent.grid(row=1,column=1,padx=14,pady=8,sticky="nsew")
    tabs=MainAndAddonsTabs(root)
    with patch.object(tabs,"refresh_ranking"):
        tabs.build_play_tab(parent)
    with patch.object(tabs,"select_ranked_server") as play, patch("tab_main.webbrowser.open") as vote:
        for i in range(1,11):
            item=dict(rank=i,id=i,name=f"Test server {i}",address=f"test{i}.example.net:25565",version="1.21.11",players_online=i,players_max=100,online=True,rating_points=100-i)
            tabs._add_ranking_card(item,Image.new("RGBA",(96,96),"#59C9A6"),Image.new("RGB",(640,200),"#6FA7CA"))
        for size in ["1000x680","1180x760"]:
            root.geometry(size);settle(root)
            canvas=tabs.ranking_box._parent_canvas
            cards=tabs.ranking_box.winfo_children()
            bottom=canvas.winfo_rooty()+canvas.winfo_height()
            visible=[x for x in cards if x.winfo_rooty()+x.winfo_height()<=bottom+1]
            print("LAYOUT",size,"viewport",canvas.winfo_height(),"visible complete cards",len(visible),"card heights",[c.winfo_height() for c in cards[:3]])
            assert len(visible)>=3, f"Only {len(visible)} whole cards visible at {size}"
            assert cards[0].winfo_width()<=canvas.winfo_width()+1
        def walk(w):
            for x in w.winfo_children():
                yield x
                yield from walk(x)
        buttons=[x for x in walk(cards[0]) if isinstance(x,ctk.CTkButton)]
        next(x for x in buttons if x.cget("text")=="Играть").invoke()
        next(x for x in buttons if x.cget("text")=="Голосовать").invoke()
        play.assert_called_once();vote.assert_called_once_with("https://sparky-monitoring.ru/server/1")
        print("Ranking click handlers PASS")
    root.destroy()

if __name__=="__main__":main()

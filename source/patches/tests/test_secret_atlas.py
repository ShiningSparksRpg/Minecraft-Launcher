import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from secret_atlas import request, PATH
from secret_scene import load, render
from sparky_identity import ProjectError


class AtlasTests(unittest.TestCase):
    def setUp(self):
        self.state = {"inventory":["pet88"], "gifts":[], "wear":"pet88", "items":list(load(False)["catalog"].items()),
                      "revision":7,"pose":"idle","visit":"home"}
        self.client = SimpleNamespace(account=SimpleNamespace(id="8"),_request=Mock(
            return_value={"account":"8","success":True,"data":self.state}))

    def test_no_client_owned_progress(self):
        self.assertIs(request(self.client,"8",None),self.state)
        self.client._request.assert_called_once_with("POST",PATH,json={"action":"sync"},
                                                      headers={"X-Sparky-Atlas-Owner":"8"})
        request(self.client,"8",7,"theme",False)
        self.assertEqual(self.client._request.call_args.kwargs["json"],
                         {"revision":7, "action":"theme", "value":False})

    def test_reject_foreign_owner_or_wear(self):
        with self.assertRaises(ProjectError):
            request(self.client,"3",7,"pose","run")
        self.client._request.assert_not_called()
        self.client._request.return_value["account"]="2"
        with self.assertRaises(ProjectError):
            request(self.client,"8",7)
        self.client._request.return_value["account"]="8"
        self.state["wear"]="keeper"
        with self.assertRaises(ProjectError):
            request(self.client,"8",7)

    def test_exported_models_and_both_companions(self):
        models=load(False)["catalog"]
        self.assertEqual(len(models),20)
        self.assertEqual(set(load(True)["catalog"]),{"keeper","origin","evolved"})
        for pose in ("idle","run","jump","glide"):
            pictures=set()
            for item in [*models,"keeper"]:
                pic=render(item,False,pose,0,9,size=166)
                left,top,right,bottom=pic.getbbox()
                self.assertTrue(min(left,top,166-right,166-bottom)>0,(item,pose))
                pictures.add(pic.tobytes())
            self.assertEqual(len(pictures),21)
            self.assertNotIn(render("keeper",True,pose,0,9,size=166).tobytes(),pictures)
        self.assertNotEqual(render("keeper",False,"run",0,3).tobytes(),
                            render("keeper",False,"run",0,9).tobytes())

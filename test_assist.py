import base64
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

import application_server as server
import assist
import study


INDEX = server.STATE_DIR / "guide.sqlite3"
ANSWER = {"answer":"The dot product measures alignment.", "video_query":"dot product intuition"}


class ProviderTests(unittest.TestCase):
    @patch("assist.executable", side_effect=lambda name:name)
    def test_attachment_protocol_and_isolation(self, _):
        with tempfile.TemporaryDirectory() as tmp:
            image = b"selected pixels"
            args, stdin = assist.provider_command("codex",Path(tmp),"private question",image)
            self.assertEqual(stdin,"private question")
            self.assertNotIn(stdin, " ".join(args))
            self.assertEqual(Path(args[args.index("--image")+1]).read_bytes(),image)
            self.assertIn("--ephemeral",args)
            self.assertEqual(args[args.index("--sandbox")+1],"read-only")
            args, stdin = assist.provider_command("claude",Path(tmp),"private question",image)
            self.assertEqual(args[args.index("--tools")+1],"")
            self.assertEqual(args[args.index("--output-format")+1],"stream-json")
            self.assertIn("--verbose", args)
            photo, text = json.loads(stdin)["message"]["content"]
            self.assertEqual(base64.b64decode(photo["source"]["data"]),image)
            self.assertEqual(text["text"],"private question")
            output = '{}\n' + json.dumps(dict(structured_output=ANSWER)) + "\n"
            self.assertEqual(assist.answer_fields("claude",output,True),tuple(ANSWER.values()))
            args, stdin = assist.provider_command("claude",Path(tmp),"test",None)
            self.assertEqual((args[args.index("--output-format")+1],stdin),("json","test"))
        with patch.dict(os.environ,JOB_SMTP_PASSWORD="private",ANTHROPIC_API_KEY="secret",CODEX_API_KEY="secret"):
            for name in ("codex","claude","youtube"):
                self.assertNotIn("JOB_SMTP_PASSWORD",assist.environment(name))
            self.assertNotIn("ANTHROPIC_API_KEY",assist.environment("codex"))
            self.assertNotIn("CODEX_API_KEY",assist.environment("claude"))
            self.assertNotIn("CODEX_API_KEY",assist.environment("youtube"))

    def test_no_unrequested_or_unsafe_search(self):
        self.assertEqual(assist.answer_fields("codex",json.dumps(ANSWER),False)[1],"")
        for value in ("https://example.org", "example.org", "a@b.com", "9876543210", "a; echo hello"):
            raw = json.dumps(dict(ANSWER,video_query=value))
            self.assertEqual(assist.answer_fields("codex",raw,True)[1],"")
        for raw in ("", "unstructured", '{"answer":"{}"}', '{"is_error":true}'):
            with self.assertRaises(ValueError):
                assist.answer_fields("claude",raw,True)

    def test_timeout_and_cancellation(self):
        helper = assist.Assistant()
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError,"timed out"):
                helper.run([sys.executable,"-c","import time;time.sleep(30)"],tmp,"codex",timeout=.1)
            self.assertIsNone(helper.process)
            helper.active = str(uuid4())
            self.assertFalse(helper.handle(None,None,dict(action="stop",id="other"))["stopped"])
            self.assertTrue(helper.handle(None,None,dict(action="stop",id=helper.active))["stopped"])
            with self.assertRaisesRegex(ValueError,"stopped"):
                helper.run([],tmp,"codex")


@unittest.skipUnless(server.guide_ready(INDEX), "Install the optional study guide first")
class ConversationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.storage = server.Storage(Path(folder.name), INDEX)
        self.helper = assist.Assistant()
        self.first = dict(action="ask",id=str(uuid4()),provider="codex",question="Explain this.",
                          excerpt="Scaled dot-product attention",page=2365,videos=True)

    def send(self, **changes):
        return self.helper.handle(self.storage,None,{**self.first, **changes})["turn"]

    @patch("assist.executable",side_effect=lambda name:name)
    def test_followups_search_and_delete(self, _):
        sample = dict(title="Attention",channel="3Blue1Brown",duration=120,id="eMlx5fFNoYc")
        result = "\n".join(map(json.dumps,[sample, sample, dict(sample,id="invalid"),
                                            dict(sample,id="wjZofJX0v4M",live_status="is_live")]))
        with patch.object(self.helper,"run",side_effect=[json.dumps(ANSWER),result]) as run:
            first = self.send()
            model, videos = run.call_args_list
            prompt = json.loads(model.args[3])
            self.assertEqual(prompt["current"]["excerpt"],self.first["excerpt"])
            self.assertEqual(prompt["recent"],[])
            self.assertNotIn(self.first["excerpt"]," ".join(videos.args[0]))
            self.assertEqual(videos.args[0][-1],"ytsearch6:dot product intuition")
            self.assertEqual(len(first["videos"]),1)
            card = first["videos"][0]
            self.assertEqual(card["url"],"https://www.youtube.com/watch?v=eMlx5fFNoYc")
        with self.storage.connect(write=True) as db:
            study.save_study(db,dict(action="resource",url=card["url"],title=card["title"]))
        thread = first["thread"]
        follow = dict(thread=thread,last=first["id"],id=str(uuid4()),provider="claude")
        with patch.object(self.helper,"run",return_value=json.dumps(ANSWER)) as run:
            with self.assertRaisesRegex(ValueError,"conversation changed"):
                self.send(**follow)
            with self.assertRaisesRegex(ValueError,"already been answered"):
                self.send()
            run.assert_not_called()
            last = first
            for i in range(8):
                last = self.send(id=str(uuid4()),thread=thread,last=last["id"],question=f"Why scale? {i}",
                                 videos=False,excerpt="",page=None)
                self.assertEqual(last["query"],"")
            recent = json.loads(run.call_args.args[3])["recent"]
            suggested = json.loads(run.call_args_list[0].args[3])["recent"][0]["videos"]
            self.assertEqual(suggested,[dict(title="Attention",channel="3Blue1Brown",seconds=120)])
            self.assertEqual(len(recent),6)
            self.assertEqual(recent[0]["question"],"Why scale? 1")
            self.assertEqual(run.call_count,8)
        with self.storage.connect() as db:
            self.assertEqual(len(assist.conversations(db)),1)
            self.assertTrue(assist.messages(db,thread)[0]["videos"][0]["saved"])
        self.helper.handle(self.storage,None,dict(action="delete",thread=thread))
        with self.storage.connect() as db:
            self.assertFalse(assist.messages(db,thread))
            self.assertEqual(db.execute("SELECT count(*) FROM chat_videos").fetchone()[0],0)
            self.assertEqual(db.execute("SELECT title FROM saved_links WHERE url=?",(card["url"],)).fetchone()[0],"Attention")

    def test_invalid_input_never_reaches_provider(self):
        with patch.object(self.helper,"run") as run:
            for data in [dict(question=" "),dict(provider="other"),dict(page=0),dict(excerpt="a"*6001),
                         dict(box=[0,0,1,1]),dict(box=[0,1,0,1],excerpt="")]:
                with self.assertRaises(ValueError):
                    self.send(**data)
            run.assert_not_called()
            self.assertIsNone(self.helper.active)

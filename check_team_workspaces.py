"""Browser acceptance check for the isolated team_demo.py workspaces (optional Playwright)."""

import json
import os
from uuid import uuid4
from playwright.sync_api import expect, sync_playwright

BASE = int(os.getenv("BELFORT_DEMO_BASE_PORT", "8761"))
FIRST = f"http://127.0.0.1:{BASE}"
SECOND = f"http://127.0.0.1:{BASE+1}"
PAIN = f"We lose time checking the temperature of chilled loads at dispatch for load {uuid4().hex[:8]}."
QUESTION = "Which temperature reading determines whether dispatch can release the load?"
FAKE_DEVICES = """delete window.documentPictureInPicture;
Object.defineProperty(navigator,'mediaDevices',{value:{
 async getDisplayMedia(){const s=document.createElement('canvas').captureStream(1);
 s.getVideoTracks()[0].getSettings=()=>({displaySurface:'browser'});
 s.addTrack(new AudioContext().createMediaStreamDestination().stream.getAudioTracks()[0]);return s;},
 async getUserMedia(){return new AudioContext().createMediaStreamDestination().stream;}}});"""


def run():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("BELFORT_TEST_CHROME"))
        a, b = browser.new_context(), browser.new_context()
        a.add_init_script(FAKE_DEVICES)
        page = a.new_page()
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        sockets = []

        def stream(ws):
            sockets.append(ws)

            def receive(msg):
                if msg == "stop":
                    ws.send(json.dumps(dict(type="end", text="Synthetic call ended.")))
                    ws.close()

            ws.on_message(receive)

        page.route_web_socket("**/api/live*", stream)
        page.goto(FIRST)
        page.locator("#settings summary").click()
        page.get_by_label("Call analysis").select_option("local")
        page.locator("#settings summary").click()
        expect(page.locator("#meetingStatus")).to_contain_text("synthetic meeting")
        expect(page.locator("#meetingSelect")).to_have_value("rep-one")
        expect(page.locator("#customer")).to_have_value("freight.example")
        expect(page.locator("#lastCall")).to_contain_text("Last call")
        page.locator("#float").click()
        for _ in range(50):
            if sockets:
                break
            page.wait_for_timeout(100)
        socket = sockets[0]

        def say(source, text):
            socket.send(
                json.dumps(
                    dict(
                        type="turn", source=source, text=text, at=6, provider="Fixture"
                    )
                )
            )

        say("Meeting audio", "How do you stop groceries spoiling during transit?")
        expect(page.locator("#topicSource")).to_contain_text(
            "Transport policy.md · line 2", timeout=30000
        )
        expect(page.locator("#topicSource")).to_contain_text(
            "Previous dispatch review.md · line 2"
        )
        expect(page.locator("#topicSource")).to_contain_text("chilled truck")
        expect(page.locator("#topicSource")).not_to_contain_text("confidential")
        say("Meeting audio", PAIN)
        expect(page.locator("#knowledgeStatus")).to_have_text("Company sources found")
        page.locator("#knowledgeStatus").click()
        expect(page.locator("#topicSource")).to_contain_text(
            "Dispatch guide.md · line 2"
        )
        expect(page.locator("#question")).to_have_text(QUESTION)
        page.locator("#helpful").click()
        say("Rep microphone", QUESTION)
        expect(page.locator("#askedLog")).to_contain_text(QUESTION)
        say(
            "Meeting audio",
            "The dispatcher records the temperature, then the manager approves the load.",
        )
        expect(page.locator("#repMap svg")).to_be_visible(timeout=180000)
        with page.expect_popup() as popup:
            page.locator("#panelMap").click()
        public = popup.value
        expect(public.locator("#customerMap svg")).to_be_visible()
        assert all(
            name not in public.locator("body").inner_text()
            for name in (
                "Dispatch guide.md",
                "Previous dispatch review.md",
                "Transport policy.md",
            )
        )
        assert public.locator("#topicSource").count() == 0
        page.locator("#stop").click()
        expect(page.locator("#saveHistory")).to_be_enabled(timeout=180000)
        page.locator("#saveHistory").click()
        expect(page.locator("#saveStatus")).to_have_text(
            "Saved for freight.example.", timeout=180000
        )
        colleague = b.new_page()
        colleague.goto(SECOND)
        expect(colleague.locator("#meetingSelect")).to_have_value("rep-two")
        expect(colleague.locator("#lastCall")).to_contain_text(PAIN)
        colleague.locator("#teamReport summary").click()
        expect(colleague.locator("#teamNumbers")).to_contain_text("Previous 7 days")
        expect(colleague.locator("#teamNumbers")).to_contain_text("Invoices sit unpaid")
        expect(colleague.locator("#teamNumbers")).not_to_contain_text("Supplier bills are overdue")
        assert not errors, errors
        print(
            "Passed: scheduled customer → sourced question → spoken question tracked → private map separation → reviewed handoff on a second workspace → team comparison."
        )
        browser.close()


if __name__ == "__main__":
    run()

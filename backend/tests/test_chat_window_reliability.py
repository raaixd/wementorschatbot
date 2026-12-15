"""Chat window behaviour that a visitor would notice if it broke. These read
index.html as text, so they run without a browser; the behaviour itself was
checked in Chromium on desktop and phone sizes."""

import pathlib
import re

PAGE = (pathlib.Path(__file__).resolve().parents[2] / "index.html").read_text(encoding="utf-8")
STYLES = PAGE[PAGE.index('<style id="chatbot-styles">') :]
STYLES = STYLES[: STYLES.index("</style>")]
SCRIPT = PAGE[PAGE.index("/* ---------------- WeMentors chatbot ---------------- */") :]


def _function(name):
    start = SCRIPT.index(f"function {name}(")
    depth = 0
    for i in range(SCRIPT.index(") {", start) + 2, len(SCRIPT)):
        depth += {"{": 1, "}": -1}.get(SCRIPT[i], 0)
        if depth == 0:
            return SCRIPT[start : i + 1]
    raise AssertionError(name)


def test_the_back_to_top_button_is_moved_clear_of_the_chat_button():
    # Both sit in the bottom-right corner; the chat button used to cover it.
    rules = re.findall(r"\.top-btn\{bottom:(\d+)px", STYLES)
    assert len(rules) == 2  # desktop and phones
    assert all(int(b) >= 86 for b in rules)


def test_an_open_chat_is_hidden_while_the_demo_form_is_open():
    rule = next(line for line in STYLES.splitlines() if "body:has(#modalOverlay.open)" in line)
    assert "body:has(#modalOverlay.open) #chatbotPanel" in rule and rule.endswith("{display:none}")


def test_a_timed_out_request_tells_the_visitor_and_offers_a_retry():
    send = _function("sendToBackend")
    assert "controller.timedOut = true" in send
    assert "throw new Error('timeout')" in send
    handle = _function("handleUserMessage")
    # Only a request cancelled by "start over" ends silently.
    assert "error.name === 'AbortError'" in handle
    assert "addErrorMessage(kind" in handle
    assert "Try again" in _function("addErrorMessage")


def test_a_retry_reuses_the_request_id_and_does_not_repeat_the_message():
    handle = _function("handleUserMessage")
    assert "const reqId = retryOf || newRequestId();" in handle
    assert "if (!retryOf) {" in handle
    assert "handleUserMessage(text, source, reqId)" in handle


def test_offline_visitors_are_told_so_before_any_request():
    assert "if (navigator.onLine === false) throw new Error('offline');" in _function("sendToBackend")


def test_recent_turns_go_with_each_message_and_start_over_clears_them():
    assert "history: chatHistory" in _function("sendToBackend")
    assert "rememberTurn('user', text);" in _function("handleUserMessage")
    clear = SCRIPT[SCRIPT.index("chatbotClear.addEventListener") :]
    assert "chatHistory = [];" in clear[: clear.index("});")]


def test_the_text_box_stays_usable_while_a_reply_is_on_its_way():
    # Disabling it closed the phone keyboard after every message.
    assert "chatbotInput.disabled" not in SCRIPT


def test_code_and_links_are_set_aside_before_emphasis():
    parse = _function("parseInlineMarkdown")
    assert "___CODE_" not in parse  # the old marker was itself read as bold-italic
    assert parse.index("keep(`<code>") < parse.index("s = emphasis(s)")
    assert parse.index("keep(`<a href") < parse.index("s = emphasis(s)")


def test_the_typing_indicator_is_announced_once():
    typing = _function("showTyping")
    assert "setAttribute('role'" not in typing
    assert "aria-label" not in typing


def test_the_chat_button_label_and_dialog_state_follow_the_chat():
    panel = _function("setPanelOpen")
    assert "'Close WeMentors Assistant chat'" in panel
    assert "chatbotPanel.setAttribute('aria-modal', String(open && phoneLayout.matches))" in panel
    assert "chatbotPanel.focus(" in panel


def test_reduced_motion_covers_animated_decorations_and_scrolling():
    assert "#chatbotPanel *::after" in STYLES
    assert "scrollBehavior(options.behavior" in _function("scrollToLatest")


def test_form_borders_and_placeholder_text_are_readable():
    def ratio(hex_colour):
        rgb = [int(hex_colour[i : i + 2], 16) / 255 for i in (0, 2, 4)]
        lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
        lum = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
        return 1.05 / (lum + 0.05)  # against white

    border = re.search(r"--chat-field:#([0-9a-f]{6})", STYLES).group(1)
    placeholder = re.search(r"#chatbotInput::placeholder\{color:#([0-9a-f]{6})\}", STYLES).group(1)
    assert ratio(border) >= 3.0
    assert ratio(placeholder) >= 4.5


def test_a_reply_replaces_the_typing_note_without_waiting():
    handle = _function("handleUserMessage")
    success = handle[: handle.index("} catch (error)")]
    assert "removeTypingNow(typing);" in success
    assert "await removeTypingSmoothly" not in success


def test_the_chat_survives_a_reload_and_start_over_wipes_it():
    handle = _function("handleUserMessage")
    success = handle[: handle.index("} catch (error)")]
    assert "saveTurn(text, responseData.reply);" in success
    # Only answered turns are kept; error notes are not saved.
    assert "saveTurn" not in handle[handle.index("} catch (error)") :]
    assert "forgetTranscript();" in SCRIPT[SCRIPT.index("chatbotClear.addEventListener") :]
    restore = _function("restoreTranscript")
    # Saved text goes back through the same escaping renderer as live replies.
    assert "addChatbotMessage(m.text, m.sender)" in restore
    assert "innerHTML" not in restore
    assert "restoreTranscript();" in SCRIPT


def test_whatsapp_links_carry_the_visitors_question_safely():
    href = _function("whatsappHref")
    assert "encodeURIComponent(text)" in href
    assert "q.slice(0, 297)" in href  # long questions are shortened
    assert "href: whatsappHref()" in _function("contactActionsFor")
    assert "lastQuestion = '';" in SCRIPT[SCRIPT.index("chatbotClear.addEventListener") :]


def test_the_greeting_changes_only_before_the_conversation_starts():
    fit = _function("fitGreetingToPage")
    assert "if (!document.getElementById('chatbotStart')) return;" in fit
    assert "textContent" in fit and "innerHTML" not in fit

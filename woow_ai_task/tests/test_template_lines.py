# -*- coding: utf-8 -*-
"""Contract v1.4 (CONTRACT.md 3.14 "Template lines at the end of answers"): a line at the end of an answer that
holds only ``[<word>]`` or ``[/<word>]`` of a chat template is removed, before and again after the labels at the
start; in every path an answer or a push text takes (clean_answer)."""

import json
import time
from unittest.mock import patch

from odoo.tests.common import HttpCase, tagged

from odoo.addons.woow_ai_task.models.ai_assistant_backend import TEMPLATE_WORDS, clean_answer, strip_template_lines

from .common import (BACKEND_POST, AiTaskFixtures, ProjectAiCase, delta, http_response, openai_ok,
                     run_after_commit_usage, sse_event, sse_response)

CASES = [
    # (text, after strip_template_lines)
    ('好的，今天不營業。  \n\n[Response]', '好的，今天不營業。'),
    ('收到。\n[/INST]\r\n [user] ', '收到。'),
    ('好的\n\n[END]　\n​[Answer]', '好的'),
    ('好的\n[response]', '好的'),
    ('好的\n[RESPONSE]', '好的'),
    ('好的\n﻿[Eos]﻿', '好的'),
    ('好的\n[/Response]', '好的'),
    ('好的\n[Assistant]\n[Human]\n[System]\n[Question]\n[Input]\n[Instruction]\n[Context]\n[Output]\n[Reply]\n'
     '[Inst]\n[End]\n[User]', '好的'),
    # not removed
    ('請按 [Reply] 回覆', '請按 [Reply] 回覆'),
    ('好的 [Response]', '好的 [Response]'),
    ('[Response]\n您好', '[Response]\n您好'),
    ('第一行\n[Response]\n第三行', '第一行\n[Response]\n第三行'),
    ('好的\n[回應]', '好的\n[回應]'),
    ('好的\n[Responses]', '好的\n[Responses]'),
    ('好的\n[ Response ]', '好的\n[ Response ]'),
    ('好的\n[Response:]', '好的\n[Response:]'),
    ('好的\n[Response] 結尾', '好的\n[Response] 結尾'),
    ('好的\n[Response] 結尾', '好的\n[Response] 結尾'),  # U+2028 is white space, not a line break
    ('好的\n[AI]', '好的\n[AI]'),
    ('好的\n[Bot]', '好的\n[Bot]'),
    ('好的\n[ınput]', '好的\n[ınput]'),          # dotless i
    ('好的\n[Rеsponse]', '好的\n[Rеsponse]'),    # Cyrillic e
    ('好的\n［Response］', '好的\n［Response］'),  # full-width brackets
    ('好的\n[[handoff]]', '好的\n[[handoff]]'),
    ('好的\n[]', '好的\n[]'),
    ('好的\n[/]', '好的\n[/]'),
    ('好的\n[//end]', '好的\n[//end]'),
    ('  好的', '  好的'),  # nothing removed: the text comes back as it is
    # only template lines: nothing left
    ('[Response]', ''),
    ('\n[Response]\n[END]\n', ''),
]


@tagged('post_install', '-at_install', 'woow_ai_task')
class TestTemplateLinesPure(ProjectAiCase):

    def test_the_fifteen_words(self):
        self.assertEqual(len(TEMPLATE_WORDS), 15)

    def test_strip_template_lines(self):
        for text, expected in CASES:
            self.assertEqual(strip_template_lines(text), expected, repr(text))
        self.assertEqual(strip_template_lines(''), '')

    def test_clean_answer_labels_and_template_lines(self):
        self.assertEqual(clean_answer('[真人客服 小美] 好的\n[Answer]'), '好的')
        self.assertEqual(clean_answer('[客戶 陳先生] [Response]'), '')
        self.assertEqual(clean_answer('<think>x</think>[客戶 陳先生] 好的\n[Response]\n[END]'), '好的')
        self.assertEqual(clean_answer('[Response]'), '')

    def test_name_only_labels(self):
        names = ['王小明', '李四']
        self.assertEqual(clean_answer('[王小明] 好的\n[Response]', names), '好的')
        self.assertEqual(clean_answer('[王小明] 做A\n[李四] 做B\n[Response]', names), '[王小明] 做A\n[李四] 做B')
        self.assertEqual(clean_answer('[王小明] [Response]', names), '')

    def test_kind_labels_of_the_customer_chat(self):
        self.assertEqual(clean_answer('[其他 Otto] 好的\n[Response]', kinds=('其他',)), '好的')
        self.assertEqual(clean_answer('[其他 Otto]\n[Response]', kinds=('其他',)), '')

    def test_linear_time(self):
        started = time.time()
        self.assertEqual(clean_answer('好的' + '\n[Response]' * 200000), '好的')
        self.assertLess(time.time() - started, 2)


@tagged('post_install', '-at_install', 'woow_ai_task')
class TestTemplateLinesEndToEnd(ProjectAiCase):

    def history(self, chat, assistant=None):
        assistant = assistant or self.assistant
        return chat._woow_project_ai_history(assistant, chat._woow_project_ai_context_messages(assistant))

    def call(self, chat, response, assistant=None):
        assistant = assistant or self.assistant
        with patch(BACKEND_POST, return_value=response):
            return assistant._call_backend(chat, self.history(chat, assistant))

    def test_litellm_answer_internal_chat(self):
        self.open_tab(self.staff2, 'internal')  # a colleague of the chat: Staff Tina's label is a name of the chat
        chat = self.chat(self.internal)
        self.post(chat, self.internal, 'hi')
        result = self.call(chat, openai_ok('[Staff Sam] 好的，今天不營業。  \n\n[Response]'))
        self.assertEqual(result['replies'][0]['text'], '好的，今天不營業。')
        result = self.call(chat, openai_ok('[Staff Sam] 做A\n[Staff Tina] 做B\n[Response]'))
        self.assertEqual(result['replies'][0]['text'], '[Staff Sam] 做A\n[Staff Tina] 做B')

    def test_litellm_answer_customer_chat(self):
        chat = self.chat(self.portal)
        self.post(chat, self.portal, 'hi')
        result = self.call(chat, openai_ok('[其他 Otto] 好的\n[/Response]'))
        self.assertEqual(result['replies'][0]['text'], '好的')

    def test_posted_message_has_no_template_line(self):
        chat = self.chat(self.internal)
        self.post(chat, self.internal, '報價好了嗎？')
        job = self.jobs(chat)[-1]
        with patch(BACKEND_POST, return_value=openai_ok('報價已經寄出。\n\n[Response]')):
            job._run_job(commit=False)
        self.assertEqual(job.state, 'done')
        body = str(self.bot_messages(chat)[-1].body)
        self.assertIn('報價已經寄出。', body)
        self.assertNotIn('Response', body)

    def test_streamed_answer(self):
        chat = self.chat(self.internal)  # a streaming connection (ProjectAiCase)
        self.post(chat, self.internal, 'hi')
        chunks = [sse_event(delta('好的\n[Resp')), sse_event(delta('onse]')), sse_event(delta(None, 'stop')),
                  'data: [DONE]\n\n']
        result = self.call(chat, sse_response(chunks))
        self.assertEqual(result['call_log'].status, 'ok')
        self.assertEqual(result['replies'][0]['text'], '好的')

    def test_n8n_replies(self):
        chat = self.chat(self.internal, self.internal_n8n)
        self.post(chat, self.internal, 'hi')
        result = self.call(chat, http_response(200, {'replies': ['a\n[Response]', '[Staff Sam] b\n[END]']}),
                           self.internal_n8n)
        self.assertEqual([reply['text'] for reply in result['replies']], ['a', 'b'])

    def test_template_lines_only_is_an_empty_answer(self):
        chat = self.chat(self.internal)
        self.post(chat, self.internal, 'hi')
        for text in ('[Response]', '\n[Response]\n[END]\n', '[Staff Sam]\n[Response]'):
            result = self.call(chat, openai_ok(text))
            self.assertEqual(result['call_log'].status, 'invalid_response', text)
        n8n_chat = self.chat(self.internal, self.internal_n8n)
        self.post(n8n_chat, self.internal, 'hi')
        result = self.call(n8n_chat, http_response(200, {'output': '[Response]'}), self.internal_n8n)
        self.assertEqual(result['call_log'].status, 'invalid_response')


@tagged('post_install', '-at_install', 'woow_ai_task')
class TestTemplateLinesPush(AiTaskFixtures, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.setup_ai_task()

    def setUp(self):
        super().setUp()
        patcher = patch.object(type(self.env['woow.project.ai.job']), '_start_after_commit')
        patcher.start()
        self.addCleanup(patcher.stop)

    def push(self, assistant, channel, text):
        key = assistant.action_generate_push_key()['context']['default_push_key']
        response, _counts = run_after_commit_usage(self, lambda: self.url_open(
            '/woow_project_ai/v1/push', data=json.dumps({'to': {'channel_id': channel.id}, 'text': text}),
            headers={'Content-Type': 'application/json', 'Authorization': 'Bearer %s' % key}))
        return response.status_code, response.json()

    def test_push_loses_the_template_line(self):
        customer = self.open_tab(self.customer, 'customer')
        status, data = self.push(self.customer_ai, customer, '好的\n[Response]')
        self.assertEqual(status, 200, data)
        body = str(self.env['mail.message'].sudo().browse(data['message_id']).body)
        self.assertIn('好的', body)
        self.assertNotIn('Response', body)
        empty = self.push(self.customer_ai, customer, '')
        self.assertEqual(empty, (400, {'ok': False, 'error': 'empty_message'}))
        for text in ('[Response]', '\n[END]\n[/INST]', '[客戶 x]\n[Response]'):
            self.assertEqual(self.push(self.customer_ai, customer, text), empty, text)

    def test_push_internal_chat_with_a_name_label(self):
        internal = self.open_tab(self.staff, 'internal')
        status, data = self.push(self.internal_ai, internal, '[Staff Sam] 好的\n[Response]')
        self.assertEqual(status, 200, data)
        body = str(self.env['mail.message'].sudo().browse(data['message_id']).body)
        self.assertIn('好的', body)
        self.assertNotIn('Staff Sam', body)
        self.assertNotIn('Response', body)
        self.assertEqual(self.push(self.internal_ai, internal, '[Staff Sam]\n[Response]'),
                         (400, {'ok': False, 'error': 'empty_message'}))

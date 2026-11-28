"""Search parser contracts with fake model/map responses; no paid requests."""
import json
import unittest
from unittest.mock import AsyncMock, patch
import test_customer as fixtures

api = fixtures.api


class ParseTests(unittest.TestCase):
    def setUp(self):
        self.client = fixtures.TestClient(api.app, base_url='https://testserver')
        api._hits.clear()

    def parse(self, filters, query, timestamp=1795881000):
        prompts = []

        class Model(fixtures.Provider):
            async def post(self, url, **kwargs):
                prompts.append(kwargs['json']['messages'][0]['content'])
                return fixtures.Reply({'choices': [{'message': {'content': json.dumps(filters)}}]})

        with patch.object(api.httpx, 'AsyncClient', Model), patch.object(api, 'geocode', AsyncMock(return_value=None)), patch.object(api.time, 'time', return_value=timestamp):
            response = self.client.post('/api/parse', json={'q': query, 'areas': ['Kasavanahalli', 'Whitefield']})
        self.assertEqual(response.status_code, 200)
        return response.json(), prompts[0]

    def test_explicit_open_to_all_is_a_supported_preference(self):
        result, prompt = self.parse({'for': 'Any', 'areas': ['Kasavanahalli']}, 'open to all room in Kasavanahalli')
        self.assertEqual(result['filters']['for'], 'Any')
        self.assertIn('"open to all", "any gender", "male or female" = Any', prompt)
        self.assertIn('Omit when no preference is stated', prompt)

    def test_keywords_are_preserved_alongside_structured_filters(self):
        filters = {'areas': ['Whitefield'], 'max_rent': 20000, 'words': ['lake view']}
        result, prompt = self.parse(filters, 'lake view in Whitefield under 20k')
        self.assertEqual(result['filters'], filters)
        self.assertIn('including in combination with other filters', prompt)

    def test_prompt_date_uses_indian_date_after_utc_evening(self):
        # 28 Nov 2026 20:00 UTC is already 29 Nov in Bangalore.
        _, prompt = self.parse({'areas': ['Whitefield']}, 'Whitefield', timestamp=1795896000)
        self.assertIn('Today is 2026-11-29.', prompt)
        self.assertNotIn('TODAY', prompt)


if __name__ == '__main__':
    unittest.main()

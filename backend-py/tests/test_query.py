from app.db.postgres import execute
from app.workers.span_worker import persist_spans

from tests.conftest import span


class TestStats:
    async def test_rps_is_spans_per_second_over_the_last_minute(self, client, org):
        earlier = [span(org.service_id) for _ in range(30)]
        await persist_spans(earlier)
        await execute(
            "UPDATE spans SET created_at = NOW() - INTERVAL '30 minutes' WHERE span_id = ANY($1)",
            [s["spanId"] for s in earlier],
        )
        await persist_spans([span(org.service_id) for _ in range(30)])

        res = await org.client.get("/api/stats")
        assert res.status_code == 200
        body = res.json()
        assert int(body["total"]) == 60
        assert float(body["rps"]) == 0.5

    async def test_spans_older_than_a_minute_do_not_count_toward_rps(self, client, org):
        spans = [span(org.service_id) for _ in range(12)]
        await persist_spans(spans)
        await execute(
            "UPDATE spans SET created_at = NOW() - INTERVAL '10 minutes' WHERE service_id = $1",
            org.service_id,
        )

        body = (await org.client.get("/api/stats")).json()
        assert int(body["total"]) == 12
        assert float(body["rps"]) == 0

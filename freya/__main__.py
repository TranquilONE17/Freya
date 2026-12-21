"""An offline example of the Freya broker and evidence review path."""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from freya.core.audit import SqliteAuditLog
from freya.core.capabilities import CapabilityBroker, CapabilityDefinition, CapabilityRegistry
from freya.core.persistence import ControlStore
from freya.core.policy import SqlitePolicyEngine
from freya.media.citation_display import display_transcript
from freya.media.citation_review import TranscriptReview
from freya.media.store import MediaStore


def demo():
    with TemporaryDirectory() as tmp, closing(ControlStore(Path(tmp) / "control.sqlite")) as db, \
            closing(MediaStore(":memory:")) as catalog:
        audit = SqliteAuditLog(db)
        audit.start()
        policy = SqlitePolicyEngine(db)
        registry = CapabilityRegistry()
        broker = CapabilityBroker(registry, policy, audit)
        action = "demo.quote"
        item = catalog.add_media("local", "fixture", "Workshop lesson", "audio",
                                 "synthetic", duration=30, fingerprint="fixture",
                                 size=100, modified_ns=15)
        key = item["media_id"]
        catalog.add_segments(key, [(12, 15, "Check the bearing width twice.")], "fixture")
        shown = []

        def quote():
            def live():
                return policy.decide("local-owner", action).allow

            review = TranscriptReview(catalog, key, allowed=lambda k: k == key and live())
            row = catalog.segments(key)[0]
            proposal = dict(media_id=key, revision=review.revision, kind="verbatim",
                            segments=[dict(artifact_id=f"speech:{row['id']}",
                                           start_ms=12000, end_ms=15000, text=row["text"])])

            def render(result):
                shown.append(result.segments[0].text)
                print(f"Workshop lesson [00:12–00:15]  {shown[-1]}")

            display_transcript(review, proposal, render, live=live)

        registry.register(CapabilityDefinition(name=action, provider="fixture",
                                               handler=quote, description="Show one excerpt"))
        before = broker.invoke(action)
        print("Before permission:", before.outcome)
        grant = policy.add_rule("local-owner", action, "allow", "Temporary demo permission")
        try:
            approved = broker.invoke(action)
        finally:
            policy.remove_rule(grant)
        after = broker.invoke(action)
        print("After revocation:", after.outcome)
        check = audit.verify()
        if (before.outcome != "denied" or not approved.success or after.outcome != "denied"
                or len(shown) != 1 or not check.ok or check.events_checked != 4):
            raise RuntimeError("The demonstration failed its integrity checks.")
        print("Audit verified:", check.events_checked, "events")


if __name__ == "__main__":
    demo()

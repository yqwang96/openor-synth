from openor_synth.storage import ArtifactStore, JobStore


def test_artifact_store_is_content_addressed(tmp_path):
    store = ArtifactStore(tmp_path / "artifacts")
    digest_a, path_a = store.put_bytes(b"hello", ".txt")
    digest_b, path_b = store.put_bytes(b"hello", ".txt")
    assert digest_a == digest_b
    assert path_a == path_b
    assert path_a.read_bytes() == b"hello"


def test_job_store_is_idempotent(tmp_path):
    store = JobStore(tmp_path / "state.sqlite")
    assert store.register_candidate("a", "l", "c")
    assert not store.register_candidate("a", "l", "c")
    store.close()

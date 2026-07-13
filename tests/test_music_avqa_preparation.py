from scripts.prepare_music_avqa import make_video_disjoint_split, select_feature_shard


def _row(video_id: str, question_id: int) -> dict:
    return {
        "video_id": video_id,
        "question_id": question_id,
        "question_content": f"question {question_id}",
        "anser": "yes",
    }


def test_video_disjoint_split_is_deterministic_and_grouped_by_video():
    annotations = {
        "train": [_row(str(index), index) for index in range(8)],
        "val": [_row(str(index), 100 + index) for index in range(4, 10)],
        "test": [_row(str(index), 200 + index) for index in range(10)],
    }

    first = make_video_disjoint_split(annotations, seed=2026)
    second = make_video_disjoint_split(annotations, seed=2026)

    assert first == second
    video_sets = {split: {str(row["video_id"]) for row in rows} for split, rows in first.items()}
    assert video_sets["train"].isdisjoint(video_sets["val"])
    assert video_sets["train"].isdisjoint(video_sets["test"])
    assert video_sets["val"].isdisjoint(video_sets["test"])
    assert set().union(*video_sets.values()) == {str(index) for index in range(10)}


def test_feature_shards_are_disjoint_and_complete():
    video_ids = [str(index) for index in range(11)]
    shards = [set(select_feature_shard(video_ids, 3, index)) for index in range(3)]
    assert set.union(*shards) == set(video_ids)
    assert all(shards[left].isdisjoint(shards[right]) for left in range(3) for right in range(left))

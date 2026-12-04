from launch_picker import profile_rows, release_rows, direct_version_rows


def test_duplicate_profile_identity():
    p = {"id": "test", "minecraft_version": "1.21.1", "loader": "fabric"}
    assert len(profile_rows([p, p], "1.21.1", "vanilla")) == 2


def test_missing_default_release():
    assert release_rows([{"id": "1.21.1", "type": "release"}], None)[0].key == "1.21.1"


def test_generator_profiles_not_consumed_twice():
    p = {"id": "quick-1-21-1-fabric", "minecraft_version": "1.21.1", "loader": "fabric"}
    rows = direct_version_rows(iter([p]), [{"id": "1.21.1", "type": "release"}], {"fabric": {"1.21.1"}}, "1.21.1", "vanilla")
    assert sum(row.title == "Fabric 1.21.1" for row in rows) == 1

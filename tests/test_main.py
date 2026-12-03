from leaf_vein_order.__main__ import standalone_working_dir


def test_standalone_working_dir_prefers_the_app_folder(tmp_path):
    app = tmp_path / "LeafVeinOrder"
    app.mkdir()
    folder = standalone_working_dir(app / "LeafVeinOrder.exe", tmp_path / "Documents")
    assert folder == app.resolve()


def test_standalone_working_dir_falls_back_to_documents(tmp_path):
    missing = tmp_path / "missing" / "LeafVeinOrder"
    folder = standalone_working_dir(missing, tmp_path / "Documents")
    assert folder == tmp_path / "Documents" / "LeafVeinOrder"

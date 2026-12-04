from wua_chacha.__main__ import main


def test_headless_generation(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["wua_chacha", "--seed", "42"])
    main()
    output = capsys.readouterr().out
    assert "Seed 42" in output
    assert "Storey 1 (z=1)" in output
    assert "Storey 2 (z=3)" in output


def test_headless_collapse(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["wua_chacha", "--collapse-demo"])
    main()
    output = capsys.readouterr().out
    assert "14 unsupported voxels became debris" in output
    assert "After damage: z=2" in output

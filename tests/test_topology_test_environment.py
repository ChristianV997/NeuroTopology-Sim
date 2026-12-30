from types import SimpleNamespace

from scripts.check_topology_test_environment import inspect_environment


def test_import_failures_are_not_marked_available():
    def run(argv, **kwargs):
        assert argv[1:3] == ['-B', '-c']
        return SimpleNamespace(returncode=1 if argv[-1] == 'import ripser' else 0,
                               stderr='native import failed')

    results = inspect_environment(run=run)
    assert results['ripser']['status'] == 'broken'
    assert results['numpy']['status'] == 'available'
    assert results['ripser']['detail'] == 'native import failed'

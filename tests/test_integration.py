import json
import tempfile
from pathlib import Path

from utils import chdir, directory_tree, home
from emanate import cli


def main(*pargs):
    """Converts arguments, prints them and the cwd, then calls emanate's main"""
    args = [x if isinstance(x, str) else str(x) for x in pargs]
    print('cwd:', Path.cwd())
    print('emanate', *args)
    cli.main(args)


def helper(tree=None, source='src', options=lambda _: []):
    """Run main in clean environments, with various '--source' options.

    Each invocation is done against a separate, temporary directory.
    main is currently run 3 times:
    - from the current working directory, with `--source tmpdir/src`;
    - from `tmpdir`, with `--source src`;
    - from `tmpdir/src`, without --source argument.
    """
    homedir = Path(tempfile.mkdtemp())
    with home(homedir):
        with chdir(homedir):
            with directory_tree(tree) as tmpdir:
                main('--source', tmpdir / source, *options(tmpdir))
                yield tmpdir

            with directory_tree(tree) as tmpdir:
                with chdir(tmpdir):
                    main('--source', source, *options(tmpdir))
                    yield tmpdir

            with directory_tree(tree) as tmpdir:
                with chdir(tmpdir / source):
                    main(*options(tmpdir))
                    yield tmpdir

    # Implicitely asserts that `homedir` == `cwd` is empty
    homedir.rmdir()


def test_config_relative_path():
    """Test paths relative to the configuration file."""
    for tmpdir in helper(
            tree={
                'src': {
                    'foo': '',
                    'emanate.json': json.dumps({
                        'destination': str(Path('..') / 'dest'),
                    }),
                },
                'dest': {},
            }):
        assert (tmpdir / 'dest' / 'foo').samefile(tmpdir / 'src'  / 'foo')
        assert not (tmpdir / 'dest' / 'emanate.json').exists()


def test_no_config():
    """Test emanate without configuration file.

    This is a reproducing testcase for issue #8.
    """
    for tmpdir in helper(
            tree={
                'src': {
                    'foo': '',
                    'bar': {'baz': ''},
                },
                'dest': {},
            },
            options=lambda tmpdir: ['--dest', tmpdir / 'dest'],
    ):
        assert (tmpdir / 'dest' / 'foo').samefile(tmpdir / 'src'  / 'foo')
        assert (tmpdir / 'dest' / 'bar' / 'baz').samefile(
            tmpdir / 'src'  / 'bar' / 'baz',
        )


def test_empty_config():
    """Test emanate with an empty configuration file."""
    for tmpdir in helper(
            tree={
                'src': {
                    'foo': '',
                    'emanate.json': '{}',
                    '.git': {
                        'a': 'b',
                    },
                },
                'dest': {},
            },
            options=lambda tmpdir: ['--dest', tmpdir / 'dest'],
    ):
        assert (tmpdir / 'dest' / 'foo').samefile(tmpdir / 'src'  / 'foo')
        assert not (tmpdir / 'dest'  / 'emanate.json').exists()
        # This catches issue #144.
        assert not (tmpdir / 'dest'  / '.git').exists()


def test_clean():
    """Test cleaning an existing destination directory."""
    for tmpdir in helper(
            tree={
                'src': {
                    'bar': '',
                    'foo': '',
                    'emanate.json': json.dumps({
                        'destination': str(Path('..') / 'dest'),
                    }),
                },
                'dest': {
                    'foo': {
                        'type': 'link',
                        'target': str(Path('..') / 'src' / 'foo'),
                    },
                },
            },
            options=lambda _: ['clean']):
        for filename in ['bar', 'foo']:
            assert not (tmpdir / 'dest' / filename).exists()
            assert (tmpdir / 'src' / filename).exists()

        assert (tmpdir / 'src' / 'emanate.json').exists()


def test_ignored_directory_with_parent_reference(tmp_path):
    """Ignore directories even when --source contains '..' (issue #267)."""
    src = tmp_path / 'src'
    dest = tmp_path / 'dest'
    dest.mkdir()
    (src / 'scripts').mkdir(parents=True)
    (src / 'scripts' / 'run').touch()
    (src / 'keep').touch()
    (src / 'emanate.json').write_text(json.dumps({'ignore': ['scripts']}))

    with chdir(dest):
        main('--source', Path('..') / 'src', '--destination', dest)

    assert not (dest / 'scripts').exists()
    assert (dest / 'keep').samefile(src / 'keep')


def test_ignored_directory_with_symlinked_source(tmp_path):
    src = tmp_path / 'src'
    alias = tmp_path / 'alias'
    dest = tmp_path / 'dest'
    dest.mkdir()
    (src / 'scripts').mkdir(parents=True)
    (src / 'keep').touch()
    (src / 'emanate.json').write_text(json.dumps({'ignore': ['scripts']}))
    alias.symlink_to(src, target_is_directory=True)

    main('--source', alias, '--destination', dest)

    assert not (dest / 'scripts').exists()
    assert (dest / 'keep').readlink() == alias / 'keep'

from pathlib import Path


app_path = Path(__file__).parent / 'src' / 'governance_demo' / 'app.py'
exec(
    compile(app_path.read_text(encoding='utf-8'), str(app_path), 'exec'),
    {
        '__name__': '__main__',
        '__package__': 'governance_demo',
        '__file__': str(app_path),
    },
)

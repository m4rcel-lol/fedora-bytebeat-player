#!/usr/bin/env python3
from __future__ import annotations
import ast, argparse, math, sys, wave, struct, subprocess, tempfile

try:
    import numpy as np
except ImportError:
    np = None

try:
    import sounddevice as sd
except ImportError:
    sd = None

_ALLOWED_BINOPS = {ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod,
                   ast.LShift, ast.RShift, ast.BitOr, ast.BitAnd, ast.BitXor, ast.Pow}
_ALLOWED_UNARYOPS = {ast.UAdd, ast.USub, ast.Invert, ast.Not}

def check_ast(node):
    if isinstance(node, ast.Expression):
        check_ast(node.body)
    elif isinstance(node, ast.BinOp):
        if type(node.op) not in _ALLOWED_BINOPS:
            raise ValueError(f"disallowed binary operator: {type(node.op).__name__}")
        check_ast(node.left)
        check_ast(node.right)
    elif isinstance(node, ast.UnaryOp):
        if type(node.op) not in _ALLOWED_UNARYOPS:
            raise ValueError(f"disallowed unary operator: {type(node.op).__name__}")
        check_ast(node.operand)
    elif isinstance(node, ast.Constant):
        if not isinstance(node.value, (int, float)):
            raise ValueError("only numeric constants allowed")
    elif isinstance(node, ast.Name):
        if node.id != 't':
            raise ValueError(f"only variable 't' is allowed, found '{node.id}'")
    elif isinstance(node, (ast.Call, ast.Attribute, ast.Compare, ast.BoolOp, ast.IfExp)):
        raise ValueError(f"disallowed expression element: {type(node).__name__}")
    elif not isinstance(node, (ast.Load,)):
        raise ValueError(f"disallowed expression element: {type(node).__name__}")

def make_evaluator(expr: str):
    expr = expr.replace("/", "//")
    parsed = ast.parse(expr, mode='eval')
    check_ast(parsed)
    code = compile(parsed, '<bytebeat_expr>', 'eval')
    def evaluator(t: int) -> int:
        local = {'t': int(t)}
        try:
            result = eval(code, {"__builtins__": None, 'math': math}, local)
            if isinstance(result, float):
                result = int(result)
            return int(result)
        except Exception:
            return 0
    return evaluator

def generate_samples(evaluator, duration=10.0, sr=8000, tstart=0):
    n_samples = int(duration * sr)
    if np is not None:
        vals = np.empty(n_samples, dtype=np.int16)
        for i in range(n_samples):
            t = tstart + i
            v = evaluator(t)
            vals[i] = np.int16(((int(v) & 0xFF) - 128) * 256)
        return vals
    else:
        out = []
        for i in range(n_samples):
            t = tstart + i
            v = evaluator(t)
            out.append(((int(v) & 0xFF) - 128) * 256)
        return out

def play_with_sounddevice(samples, sr):
    sd.play(samples.astype('float32') / 32768.0, sr)
    sd.wait()

def write_wav_and_play(samples, sr):
    with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp:
        fname = tmp.name
    frames = samples.tobytes() if not isinstance(samples, list) else b''.join(struct.pack('<h', s) for s in samples)
    with wave.open(fname, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(frames)
    try:
        subprocess.run(['aplay', fname], check=True)
    except Exception:
        try:
            subprocess.run(['ffplay', '-nodisp', '-autoexit', '-hide_banner', '-loglevel', 'panic', fname], check=True)
        except Exception:
            print("Couldn't play sound with aplay or ffplay. WAV written to:", fname)

def main():
    parser = argparse.ArgumentParser(description="Bytebeat player using .byteb files")
    parser.add_argument('file', help='path to .byteb file')
    parser.add_argument('--duration', type=float, default=12.0)
    parser.add_argument('--sr', type=int, default=8000)
    parser.add_argument('--tstart', type=int, default=0)
    args = parser.parse_args()
    try:
        with open(args.file, 'r') as f:
            expr = f.read().strip()
    except Exception as e:
        print("Could not read file:", e)
        sys.exit(1)
    try:
        evaluator = make_evaluator(expr)
    except Exception as e:
        print("Error parsing expression:", e)
        sys.exit(1)
    print(f"Generating {args.duration:.1f}s at {args.sr}Hz...")
    samples = generate_samples(evaluator, duration=args.duration, sr=args.sr, tstart=args.tstart)
    if sd is not None and np is not None:
        try:
            play_with_sounddevice(np.array(samples, dtype=np.int16), args.sr)
            return
        except Exception:
            pass
    write_wav_and_play(samples, args.sr)

if __name__ == '__main__':
    main()

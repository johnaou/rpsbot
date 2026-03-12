from flask import Flask, request, jsonify, render_template_string
from scipy import stats

app = Flask(__name__)

MOVES   = ['R', 'P', 'S']
COUNTER = {'R': 'P', 'P': 'S', 'S': 'R'}
BEATS   = {'R': 'S', 'P': 'R', 'S': 'P'}
NAMES   = {'R': 'Rock', 'P': 'Paper', 'S': 'Scissors'}


def new_state():
    after2 = {}
    for p2 in MOVES:
        for p1 in MOVES:
            after2[f"{p2},{p1}"] = {'R': 1, 'P': 1, 'S': 1}
    return {
        'overall_counts': {'R': 1, 'P': 1, 'S': 1},
        'after1_counts' : {m: {'R': 1, 'P': 1, 'S': 1} for m in MOVES},
        'after2_counts' : after2,
        'overall_score' : [1.0, 1.0],
        'after1_score'  : [1.0, 1.0],
        'after2_score'  : [1.0, 1.0],
        'history'       : [],
        'score'         : {'bot': 0, 'player': 0, 'tie': 0},
    }


# ── Bot logic ─────────────────────────────────────────────────────────────────

def get_probs(counts):
    total = sum(counts.values())
    return {m: counts[m] / total for m in MOVES}

def predict_move(state):
    n  = len(state['history'])
    p0 = get_probs(state['overall_counts'])
    p1 = get_probs(state['after1_counts'][state['history'][-1]])                            if n >= 1 else p0
    p2 = get_probs(state['after2_counts'][f"{state['history'][-2]},{state['history'][-1]}"])if n >= 2 else p0

    w0 = stats.beta(state['overall_score'][0], state['overall_score'][1]).rvs()
    w1 = stats.beta(state['after1_score'][0],  state['after1_score'][1]).rvs()              if n >= 1 else 0
    w2 = stats.beta(state['after2_score'][0],  state['after2_score'][1]).rvs()              if n >= 2 else 0
    total_w = w0 + w1 + w2 or 1

    return {m: (w0*p0[m] + w1*p1[m] + w2*p2[m]) / total_w for m in MOVES}

def update(state, yourmove):
    n = len(state['history'])

    p0 = get_probs(state['overall_counts'])
    if max(p0, key=p0.get) == yourmove: state['overall_score'][0] += 1
    else:                               state['overall_score'][1] += 1

    if n >= 1:
        p1 = get_probs(state['after1_counts'][state['history'][-1]])
        if max(p1, key=p1.get) == yourmove: state['after1_score'][0] += 1
        else:                               state['after1_score'][1] += 1

    if n >= 2:
        p2 = get_probs(state['after2_counts'][f"{state['history'][-2]},{state['history'][-1]}"])
        if max(p2, key=p2.get) == yourmove: state['after2_score'][0] += 1
        else:                               state['after2_score'][1] += 1

    state['overall_counts'][yourmove] += 1
    if n >= 1: state['after1_counts'][state['history'][-1]][yourmove] += 1
    if n >= 2: state['after2_counts'][f"{state['history'][-2]},{state['history'][-1]}"][yourmove] += 1
    state['history'].append(yourmove)

def get_outcome(bot_move, player_move):
    if bot_move == player_move:          return "Tie"
    elif BEATS[bot_move] == player_move: return "Bot wins"
    else:                                return "You win"


# ── HTML ──────────────────────────────────────────────────────────────────────

HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Bayesian RPS Bot</title>
    <style>
        body { font-family: monospace; max-width: 500px; margin: 60px auto; background: #111; color: #eee; }
        h1   { text-align: center; color: #f90; }
        .buttons { display: flex; gap: 12px; justify-content: center; margin: 24px 0; }
        button { font-size: 2rem; padding: 16px 28px; border: none; border-radius: 8px;
                 background: #333; color: #fff; cursor: pointer; transition: background 0.2s; }
        button:hover { background: #f90; color: #111; }
        #result { background: #222; border-radius: 8px; padding: 16px; margin-top: 16px; line-height: 1.8; }
        .win  { color: #4f4; }
        .lose { color: #f44; }
        .tie  { color: #ff4; }
    </style>
</head>
<body>
    <h1>🤖 Bayesian Battle Bot</h1>
    <p style="text-align:center">The bot learns your patterns. Can you beat it?</p>

    <div class="buttons">
        <button onclick="play('R')">🪨</button>
        <button onclick="play('P')">📄</button>
        <button onclick="play('S')">✂️</button>
    </div>

    <div id="result">Play a move to start!</div>

    <script>
        // state lives in the browser — completely isolated per player
        let state = null;

        async function play(move) {
            const res = await fetch('/play', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({ move, state })  // send state with every request
            });
            const data = await res.json();

            // save the updated state back into the browser
            state = data.state;

            const cls = data.outcome === 'You win' ? 'win' : data.outcome === 'Bot wins' ? 'lose' : 'tie';
            document.getElementById('result').innerHTML = `
                <b>Bot plays:</b> ${data.bot_move}<br>
                <b>You play:</b>  ${data.player_move}<br>
                <b class="${cls}">➤ ${data.outcome}</b><br><br>
                <b>Bot thinks you play:</b><br>
                🪨 Rock: ${data.probs.R}%
                📄 Paper: ${data.probs.P}%
                ✂️ Scissors: ${data.probs.S}%<br><br>
                <b>Score — Bot: ${data.score.bot}  You: ${data.score.player}  Ties: ${data.score.tie}</b>
            `;
        }
    </script>
</body>
</html>
"""

# ── Routes ────────────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return render_template_string(HTML)

@app.route('/play', methods=['POST'])
def play():
    raw = request.json.get('move', '').upper()
    if raw not in MOVES:
        return jsonify({'error': 'invalid move'}), 400

    # get state from browser, or create fresh one if first move
    state = request.json.get('state') or new_state()

    probs    = predict_move(state)
    bot_move = COUNTER[max(probs, key=probs.get)]
    outcome  = get_outcome(bot_move, raw)

    if   outcome == "Bot wins": state['score']['bot']    += 1
    elif outcome == "You win":  state['score']['player'] += 1
    else:                       state['score']['tie']    += 1

    update(state, raw)

    return jsonify({
        'bot_move'    : NAMES[bot_move],
        'player_move' : NAMES[raw],
        'outcome'     : outcome,
        'probs'       : {m: f"{probs[m]*100:.1f}" for m in MOVES},
        'score'       : state['score'],
        'state'       : state   # send updated state back to browser
    })

if __name__ == '__main__':
    app.run(debug=True)

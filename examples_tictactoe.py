import asyncio
import random
import argparse
from universal_ai_client.core import UniversalClient, ProviderConfig
from universal_ai_client.backends_mock import MockOpenAIBackend, MockLocalBackend

# Example: Claude vs GPT using the UniversalClient tool registry to play Tic-Tac-Toe.
# Both AIs "use" registered tools to suggest and apply moves. This demonstrates
# registering tools, binding Python callables, and orchestrating turns via the
# UniversalClient API. This version supports running multiple games and reporting stats.
# It also demonstrates middleware hooks for tool-call tracing.

BOARD_SIZE = 3


def board_to_str(board):
    lines = []
    for r in range(BOARD_SIZE):
        row = []
        for c in range(BOARD_SIZE):
            cell = board[r * BOARD_SIZE + c]
            row.append(cell or " ")
        lines.append("|" + "|".join(row) + "|")
    return "\n".join(lines)


# Simple tic-tac-toe logic utilities
def check_winner(board):
    lines = []
    # rows
    for r in range(BOARD_SIZE):
        lines.append(board[r * BOARD_SIZE:(r + 1) * BOARD_SIZE])
    # cols
    for c in range(BOARD_SIZE):
        lines.append([board[r * BOARD_SIZE + c] for r in range(BOARD_SIZE)])
    # diags
    lines.append([board[i * (BOARD_SIZE + 1)] for i in range(BOARD_SIZE)])
    lines.append([board[(i + 1) * (BOARD_SIZE - 1)] for i in range(BOARD_SIZE)])
    for line in lines:
        if line[0] and all(x == line[0] for x in line):
            return line[0]
    if all(cell for cell in board):
        return "draw"
    return None


async def run_single_game(seed=None, verbose=True):
    if seed is not None:
        random.seed(seed)

    # Create client with two mock providers: gpt and claude
    providers = [
        ProviderConfig("gpt", MockOpenAIBackend(), default_model="gpt-mock"),
        ProviderConfig("claude", MockLocalBackend(), default_model="claude-mock"),
    ]
    client = UniversalClient(providers=providers)

    # Add middleware hooks to trace tool calls
    def on_tool_start(tool, args=None):
        print(f"TOOL START: {tool} args={args}")

    def on_tool_end(tool, args=None, result=None):
        print(f"TOOL END: {tool} result={result}")

    client.middleware.add_hook("on_tool_call_start", on_tool_start)
    client.middleware.add_hook("on_tool_call_end", on_tool_end)

    async def tool_call_with_hooks(tool_name, tool_obj, args):
        await client.middleware.run_hook("on_tool_call_start", tool=tool_name, args=args)
        res = await tool_obj.call(args)
        await client.middleware.run_hook("on_tool_call_end", tool=tool_name, args=args, result=res)
        return res

    # Shared game state kept in closures inside the tool
    game_state = {"board": [None] * (BOARD_SIZE * BOARD_SIZE), "turns": 0}

    # Register tools
    client.register_tool({
        "name": "suggest_move",
        "description": "Suggest a tic-tac-toe move for a player. Args: {player: 'X'|'O', board: list}",
        "parameters": {"player": {"type": "string"}, "board": {"type": "array"}},
    })

    client.register_tool({
        "name": "apply_move",
        "description": "Apply a move to the shared board. Args: {player, position}. Returns board, valid, winner",
        "parameters": {"player": {"type": "string"}, "position": {"type": "integer"}},
    })

    client.register_tool({
        "name": "render_board",
        "description": "Return a text rendering of the current board.",
        "parameters": {},
    })

    # Bind tool implementations
    def suggest_move_impl(args):
        """A very simple heuristic: if can win in one, take it; else block opponent's win; else pick random empty."""
        player = args.get("player")
        board = args.get("board")
        opponent = "O" if player == "X" else "X"

        # helper to test move
        def would_win(bd, pl, pos):
            bd2 = bd.copy()
            if bd2[pos]:
                return False
            bd2[pos] = pl
            return check_winner(bd2) == pl

        empties = [i for i, v in enumerate(board) if not v]
        # win
        for p in empties:
            if would_win(board, player, p):
                return {"position": p}
        # block
        for p in empties:
            if would_win(board, opponent, p):
                return {"position": p}
        # center if free
        center = (BOARD_SIZE * BOARD_SIZE) // 2
        if center in empties:
            return {"position": center}
        # pick random
        if empties:
            return {"position": random.choice(empties)}
        return {"position": -1}

    def apply_move_impl(args):
        player = args.get("player")
        pos = int(args.get("position"))
        if pos < 0 or pos >= BOARD_SIZE * BOARD_SIZE:
            return {"valid": False, "reason": "out_of_bounds", "board": game_state["board"], "winner": None}
        if game_state["board"][pos]:
            return {"valid": False, "reason": "occupied", "board": game_state["board"], "winner": None}
        game_state["board"][pos] = player
        game_state["turns"] += 1
        winner = check_winner(game_state["board"])
        return {"valid": True, "board": game_state["board"], "winner": winner}

    def render_board_impl(args):
        return {"text": board_to_str(game_state["board"]) }

    client.tool_registry.get("suggest_move").bind(suggest_move_impl)
    client.tool_registry.get("apply_move").bind(apply_move_impl)
    client.tool_registry.get("render_board").bind(render_board_impl)

    # Play loop: alternate between gpt (X) and claude (O)
    players = [("gpt", "X"), ("claude", "O")]
    current = 0

    if verbose:
        print("Starting Tic-Tac-Toe: Claude vs GPT (tools-driven)\n")
        print("Initial board:\n", board_to_str(game_state["board"]))

    winner = None
    while True:
        provider_name, player = players[current]
        if verbose:
            print(f"\nTurn {game_state['turns']+1}: provider={provider_name} plays {player}")

        # Ask the provider to "use" the suggest_move tool. In a real setup the model could call tools via tool protocol;
        # here we directly invoke the tool to represent the provider using it.
        suggest_tool = client.tool_registry.get("suggest_move")
        apply_tool = client.tool_registry.get("apply_move")
        render_tool = client.tool_registry.get("render_board")

        # Suggest move (simulating AI calling tool) with middleware tracing
        suggestion = await tool_call_with_hooks("suggest_move", suggest_tool, {"player": player, "board": game_state["board"]})
        pos = int(suggestion.get("position", -1))
        if verbose:
            print(f"{provider_name} suggests position {pos}")

        # Apply the move (simulating AI calling apply_move tool)
        result = await tool_call_with_hooks("apply_move", apply_tool, {"player": player, "position": pos})
        if not result.get("valid"):
            if verbose:
                print(f"Invalid move by {provider_name}: {result.get('reason')}. Forfeiting.")
            winner = "O" if player == "X" else "X"
            break

        # Render board
        rendered = await tool_call_with_hooks("render_board", render_tool, {})
        if verbose:
            print(rendered.get("text"))

        if result.get("winner"):
            if result.get("winner") == "draw":
                if verbose:
                    print("Game ended in a draw.")
            else:
                if verbose:
                    print(f"Winner: {result.get('winner')}")
            winner = result.get("winner")
            break

        current = (current + 1) % 2

        # Safety cap
        if game_state["turns"] >= BOARD_SIZE * BOARD_SIZE:
            if verbose:
                print("Reached max turns, draw.")
            break

    if verbose:
        print("\nFinal board:\n", board_to_str(game_state["board"]))
        print("Result:", winner)

    return winner


async def run_multiple_games(n_games: int = 1, seed: int = None, verbose_first: bool = True):
    stats = {"X": 0, "O": 0, "draw": 0}
    for i in range(n_games):
        s = None if seed is None else seed + i
        verbose = verbose_first and i == 0
        winner = await run_single_game(seed=s, verbose=verbose)
        if winner not in stats:
            stats[winner] = 0
        stats[winner] += 1
    return stats


def main():
    parser = argparse.ArgumentParser(description="Claude vs GPT Tic-Tac-Toe (tools-driven examples)")
    parser.add_argument("--games", type=int, default=1, help="Number of games to run")
    parser.add_argument("--seed", type=int, default=None, help="Optional random seed base")
    args = parser.parse_args()

    stats = asyncio.run(run_multiple_games(n_games=args.games, seed=args.seed, verbose_first=(args.games > 0)))
    print("\nSummary:")
    print(f"X wins: {stats.get('X',0)}")
    print(f"O wins: {stats.get('O',0)}")
    print(f"Draws:  {stats.get('draw',0)}")


if __name__ == "__main__":
    main()

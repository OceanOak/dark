#!/usr/bin/env bash
# Sets up one agent for the experiment: its own git worktree of the jq-port branch, on a branch
# of its own, and its own store. Agents never share a store: parallel runs on one store wait on
# each other's locks.
#
#   jq-dark/new-agent.sh alice    worktree /home/dark/jq-agents/alice, branch agent/alice,
#                                 store /home/dark/jq-agents/alice-store
#
# The agent then works in /home/dark/jq-agents/alice/jq-dark; see AGENTS.md there.
set -euo pipefail
name="${1:?usage: new-agent.sh <name>}"
root=/home/dark/jq-agents
tree="$root/$name"
repo=/home/dark/app

git -C "$repo" worktree add -b "agent/$name" "$tree" jq-port
echo "$root/$name-store" > "$tree/jq-dark/.store"
"$tree/jq-dark/rebuild-store.sh"
echo "agent $name ready: cd $tree/jq-dark"

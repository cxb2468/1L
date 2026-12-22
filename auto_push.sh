#!/usr/bin/env bash
# ============================================================================
# auto_push.sh —— 一键「暂存 → 检查 → 提交 → 同步 → 推送」
#
#   1) git add -A      自动遵守 .gitignore（venv / 大二进制不会入库）
#   2) 提交前检查      拦截单文件 > MAX_MB（默认 50MB，GitHub 硬限制 100MB）
#                      拦截虚拟环境路径（.venv / venv / new_venv* / site-packages）
#   3) 自动安装        .git/hooks/pre-push 钩子（保留原有 Git LFS 逻辑），
#                      作为推送前的最后一道保险
#   4) 推送前同步      远程有新提交时自动 rebase；冲突则停下让你手动处理
#
# 用法（在仓库根目录或任意子目录）：
#   bash auto_push.sh                  # 用默认信息提交并推送当前分支
#   bash auto_push.sh "修复 xxx"        # 指定提交信息
#   bash auto_push.sh -n               # 只检查，不提交不推送（dry-run）
#   bash auto_push.sh -f "msg"         # 推送失败时才用 --force-with-lease 强推（慎用）
#   MAX_MB=80 bash auto_push.sh -n     # 临时放宽单文件上限
# ============================================================================
set -uo pipefail

REMOTE="${REMOTE:-origin}"
MAX_MB="${MAX_MB:-50}"
DRY_RUN=0
FORCE=0
MSG=""

usage() {
  sed -n '2,21p' "$0" | sed 's/^# \{0,1\}//'
  exit 0
}

while getopts ":nfh" opt; do
  case "$opt" in
    n) DRY_RUN=1 ;;
    f) FORCE=1 ;;
    h) usage ;;
    *) echo "未知参数: -$OPTARG（用 -h 查看用法）" >&2; exit 2 ;;
  esac
done
shift $((OPTIND - 1))
[ $# -ge 1 ] && MSG="$1"

log()  { printf '[%s] %s\n' "$(date '+%H:%M:%S')" "$*"; }
warn() { printf '[%s] [WARN] %s\n' "$(date '+%H:%M:%S')" "$*" >&2; }
die()  { printf '\n[ERROR] %s\n' "$*" >&2; exit 1; }

# 切到仓库根目录（以脚本所在目录为起点，任意位置调用都行）
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR" || die "无法进入脚本目录：$SCRIPT_DIR"
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || die "不在 Git 仓库中：$SCRIPT_DIR"
cd "$(git rev-parse --show-toplevel)" || die "无法进入仓库根目录"

# ---------------------------------------------------------------- 0. 分支检查
BRANCH="$(git symbolic-ref --short HEAD 2>/dev/null)" \
  || die "当前是游离 HEAD 状态，请先切回分支（例如 git checkout master）"
case "$BRANCH" in
  backup-*|backup/*)
    die "当前在备份分支 [$BRANCH]，禁止推送（它指向 2.3GB 的旧大历史）" ;;
esac
git remote get-url "$REMOTE" >/dev/null 2>&1 || die "没有配置远程仓库 $REMOTE"

# ------------------------------------------------- 安装/确保 pre-push 防护钩子
ensure_hook() {
  local hook=".git/hooks/pre-push"
  if [ -f "$hook" ] && grep -q 'AUTO_PUSH_GUARD' "$hook" 2>/dev/null; then
    return 0                                   # 已安装过，幂等跳过
  fi
  local with_lfs=0
  if [ -f "$hook" ] && grep -q 'git lfs pre-push' "$hook" 2>/dev/null; then
    with_lfs=1                                 # 保留 Git LFS 的原生钩子能力
  elif [ -s "$hook" ]; then
    warn "已存在自定义 pre-push 钩子，跳过安装（如需防护请手动合并守卫逻辑）"
    return 0
  fi
  mkdir -p .git/hooks
  {
    cat <<'HOOK_HEAD'
#!/usr/bin/env bash
# AUTO_PUSH_GUARD begin —— 由 auto_push.sh 生成/维护：阻止推送超限大文件与虚拟环境
input="$(cat)"
LIMIT_MB="${PRE_PUSH_MAX_MB:-95}"
zero=0000000000000000000000000000000000000000
bad=0
while read -r local_ref local_sha remote_ref remote_sha; do
  [ -z "${local_sha:-}" ] && continue
  [ "$local_sha" = "$zero" ] && continue
  case "$local_ref" in
    refs/heads/backup-*) echo "[pre-push] 拒绝推送备份分支 $local_ref" >&2; bad=1; continue ;;
  esac
  if [ "$remote_sha" = "$zero" ]; then revs="$local_sha"; else revs="$remote_sha..$local_sha"; fi
  out="$(git rev-list --objects $revs 2>/dev/null \
        | git cat-file --batch-check='%(objecttype) %(objectname) %(objectsize) %(rest)' 2>/dev/null \
        | awk -v lim="$LIMIT_MB" '$1=="blob" && ($3>lim*1048576 || $4 ~ /(^|\/)(\.venv|venv|new_venv[0-9]*)\/|site-packages\//) {printf "  %7.1f MB  %s\n", $3/1048576, $4; n++} END {if (n) exit 1}')" || {
    echo "[pre-push] 发现超限大文件或虚拟环境文件，推送已阻止：" >&2
    [ -n "$out" ] && printf '%s\n' "$out" >&2
    bad=1
  }
done <<< "$input"
[ "$bad" = 0 ] || exit 1
# AUTO_PUSH_GUARD end
HOOK_HEAD
    if [ "$with_lfs" = 1 ]; then
      cat <<'HOOK_LFS'

# ——— 以下为 Git LFS 原有逻辑（保留） ———
if command -v git-lfs >/dev/null 2>&1; then
  printf '%s\n' "$input" | git lfs pre-push "$@"
else
  echo >&2 "This repository is configured for Git LFS but 'git-lfs' was not found on your path."
  exit 2
fi
HOOK_LFS
    fi
  } > "$hook"
  chmod +x "$hook" 2>/dev/null || true
  if [ "$with_lfs" = 1 ]; then
    log "已安装 pre-push 防护钩子（保留 Git LFS 转发）"
  else
    log "已安装 pre-push 防护钩子"
  fi
}
ensure_hook

# --------------------------------------------------------------- 1. 暂存改动
if [ -n "$(git status --porcelain)" ]; then
  log "发现工作区改动，执行 git add -A ..."
  git add -A
else
  log "工作区干净，没有新增改动"
fi

# ------------------------------------------------- 2. 提交前检查：大文件/venv
offenders=()
staged_count=0
staged_bytes=0
while IFS= read -r -d '' p; do
  sz=$(git cat-file -s ":$p" 2>/dev/null || echo 0)
  staged_count=$((staged_count + 1))
  staged_bytes=$((staged_bytes + sz))
  reason=""
  if [ "$sz" -gt $((MAX_MB * 1048576)) ]; then
    reason="超过 ${MAX_MB}MB"
  fi
  if printf '%s' "$p" | grep -Eq '(^|/)(\.venv|venv|new_venv[0-9]*)/|site-packages/'; then
    reason="${reason:+$reason, }虚拟环境路径"
  fi
  if [ -n "$reason" ]; then
    mb="$(awk -v b="$sz" 'BEGIN{printf "%.1f", b/1048576}')"
    offenders+=("$(printf '%8s MB  %s  [%s]' "$mb" "$p" "$reason")")
  fi
done < <(git diff --cached --name-only -z --diff-filter=ACMR)

if [ "${#offenders[@]}" -gt 0 ]; then
  printf '\n[ERROR] 以下暂存文件不允许提交/推送：\n' >&2
  printf '  %s\n' "${offenders[@]}" >&2
  cat >&2 <<'EOF'

处理建议：
  1) 这类文件应写进 .gitignore，然后执行：  git reset -q      （只取消暂存，不动磁盘文件）
  2) 若某个被忽略的文件确实要入库：         git add -f <路径>
  3) 若确需放宽体积上限：                   MAX_MB=80 bash auto_push.sh -n 先检查
EOF
  exit 1
fi

HAS_STAGED=0
git diff --cached --quiet || HAS_STAGED=1

# ------------------------------------------------------------------- dry-run
if [ "$DRY_RUN" = 1 ]; then
  mb="$(awk -v b="$staged_bytes" 'BEGIN{printf "%.1f", b/1048576}')"
  log "[dry-run] 待提交文件数：$staged_count，合计 ${mb} MB（上限 ${MAX_MB} MB/文件）"
  git diff --cached --stat | tail -3
  git reset -q
  log "[dry-run] 检查通过，未提交、未推送（暂存已还原）"
  exit 0
fi

# --------------------------------------------------------------- 3. 本地提交
if [ "$HAS_STAGED" = 1 ]; then
  [ -n "$MSG" ] || MSG="auto: 同步 $(date '+%Y-%m-%d %H:%M:%S')"
  git commit -q -m "$MSG" || die "git commit 失败（请查看上方 git 输出）"
  log "已提交：$(git log --oneline -1)"
else
  log "没有需要提交的内容"
fi

# ------------------------------------------------- 4. 同步远程（rebase 优先）
REMOTE_SHA=""
if git ls-remote --exit-code --heads "$REMOTE" "$BRANCH" >/dev/null 2>&1; then
  git fetch -q "$REMOTE" || die "git fetch $REMOTE 失败（网络或凭据问题）"
  REMOTE_SHA="$(git rev-parse --verify -q "refs/remotes/$REMOTE/$BRANCH" || true)"
  if [ -n "$REMOTE_SHA" ] && ! git merge-base --is-ancestor "$REMOTE_SHA" HEAD; then
    log "远程 $REMOTE/$BRANCH 有新提交，先 rebase ..."
    git pull --rebase --autostash -q "$REMOTE" "$BRANCH" || {
      git rebase --abort >/dev/null 2>&1 || true
      die "rebase 发生冲突，请手动执行：git pull --rebase $REMOTE $BRANCH 解决后再重跑本脚本"
    }
  fi
else
  log "远程还没有分支 $BRANCH，将新建"
fi

LOCAL_SHA="$(git rev-parse HEAD)"
if [ -n "$REMOTE_SHA" ] && [ "$LOCAL_SHA" = "$REMOTE_SHA" ]; then
  log "本地与远程完全一致（${LOCAL_SHA:0:7}），无需推送"
  exit 0
fi

# --------------------------------------------------------------- 5. 推送到远程
push_args=(-u "$REMOTE" "$BRANCH")
[ "$FORCE" = 1 ] && push_args+=(--force-with-lease)

log "推送 $BRANCH → $REMOTE ..."
if ! git push "${push_args[@]}"; then
  if [ "$FORCE" = 1 ]; then
    die "强制推送失败，请查看上方 git 报错"
  fi
  if [ -n "$REMOTE_SHA" ]; then
    log "推送被拒绝，可能是远程刚有新提交，rebase 后重试一次 ..."
    git fetch -q "$REMOTE" || true
    git pull --rebase --autostash -q "$REMOTE" "$BRANCH" || {
      git rebase --abort >/dev/null 2>&1 || true
      die "rebase 冲突，请手动解决后再重跑本脚本"
    }
    git push "${push_args[@]}" || die "推送仍失败，请查看上方 git 报错（若是 >100MB 文件，见脚本顶部说明）"
  else
    die "推送失败，请查看上方 git 报错"
  fi
fi

log "推送完成！最新提交：$(git log --oneline -1)"
log "分支状态：$(git status -sb | head -1)"

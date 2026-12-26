#!/bin/sh
# 把「西安事变」装成当前用户的应用（KDE / XDG 应用菜单），不写系统目录。
# 用法：
#   ./desktop/install_linux.sh                 用仓库源码 + .venv 安装
#   ./desktop/install_linux.sh --bundle        用 dist/xian-incident 独立包安装（需先 build_linux.py）
#   ./desktop/install_linux.sh --autostart     同时加入开机自启
#   ./desktop/install_linux.sh --uninstall     卸载
# 可用环境变量 PREFIX 指定安装前缀，默认 ~/.local
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
PREFIX=${PREFIX:-$HOME/.local}
APP=xian-incident
BIN=$PREFIX/bin
APPS=$PREFIX/share/applications
ICONS=$PREFIX/share/icons/hicolor
OPT=$PREFIX/opt/$APP
AUTOSTART=${XDG_CONFIG_HOME:-$HOME/.config}/autostart
ASSETS=$ROOT/desktop/assets
TEMPLATE=$ROOT/desktop/$APP.desktop

bundle=0
autostart=0
uninstall=0
for arg in "$@"; do
  case $arg in
    --bundle) bundle=1 ;;
    --autostart) autostart=1 ;;
    --uninstall) uninstall=1 ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) echo "未知参数: $arg" >&2; exit 2 ;;
  esac
done

refresh() {
  if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPS" >/dev/null 2>&1 || true
  fi
  if command -v kbuildsycoca6 >/dev/null 2>&1; then
    kbuildsycoca6 >/dev/null 2>&1 || true
  fi
}

if [ "$uninstall" = 1 ]; then
  rm -f "$BIN/$APP" "$APPS/$APP.desktop" "$AUTOSTART/$APP.desktop"
  for size in 16 24 32 48 64 128 256; do
    rm -f "$ICONS/${size}x${size}/apps/$APP.png"
  done
  rm -rf "$OPT"
  refresh
  echo "已卸载「西安事变」"
  exit 0
fi

mkdir -p "$BIN" "$APPS"

if [ "$bundle" = 1 ]; then
  BUNDLE=$ROOT/dist/$APP
  if [ ! -x "$BUNDLE/$APP" ]; then
    echo "未找到独立包 $BUNDLE/$APP，请先运行 .venv/bin/python desktop/build_linux.py" >&2
    exit 1
  fi
  rm -rf "$OPT"
  mkdir -p "$OPT"
  cp -a "$BUNDLE/." "$OPT/"
  cat > "$BIN/$APP" <<EOF
#!/bin/sh
exec "$OPT/$APP" "\$@"
EOF
else
  PY=$ROOT/.venv/bin/python
  if [ ! -x "$PY" ] || [ ! -f "$ROOT/desktop/main.py" ]; then
    echo "未找到 $PY 或 desktop/main.py；请先按 README 创建 .venv 并安装依赖" >&2
    exit 1
  fi
  cat > "$BIN/$APP" <<EOF
#!/bin/sh
cd "$ROOT" || exit 1
exec "$PY" "$ROOT/desktop/main.py" "\$@"
EOF
fi
chmod 755 "$BIN/$APP"

for size in 16 24 32 48 64 128 256; do
  src=$ASSETS/$APP-$size.png
  if [ -f "$src" ]; then
    mkdir -p "$ICONS/${size}x${size}/apps"
    install -m 644 "$src" "$ICONS/${size}x${size}/apps/$APP.png"
  fi
done

EXEC_FIELD=$BIN/$APP
case $EXEC_FIELD in
  *[[:space:]]*) EXEC_LINE="Exec=\"$EXEC_FIELD\"" ;;
  *) EXEC_LINE="Exec=$EXEC_FIELD" ;;
esac
sed "s|^Exec=.*|$EXEC_LINE|" "$TEMPLATE" > "$APPS/$APP.desktop"
chmod 644 "$APPS/$APP.desktop"
if command -v desktop-file-validate >/dev/null 2>&1; then
  desktop-file-validate "$APPS/$APP.desktop"
fi

if [ "$autostart" = 1 ]; then
  mkdir -p "$AUTOSTART"
  cp "$APPS/$APP.desktop" "$AUTOSTART/$APP.desktop"
  echo "已加入开机自启：$AUTOSTART/$APP.desktop"
fi

refresh
echo "已安装：在应用菜单或 KRunner 里搜索「西安事变」"
echo "  $APPS/$APP.desktop"
echo "  $BIN/$APP"

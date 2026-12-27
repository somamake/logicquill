# LogicQuill 設計仕様

対象: v1.19.0。LogicQuill の中を理解したい人、手を入れる人のための文書です。

操作方法は [usage-ja.md](usage-ja.md)、AI 用コマンドの仕様は [ai-guide.md](ai-guide.md)、記号の描き方は [schematic-conventions.md](schematic-conventions.md) にあります。

## 0. 目的

**人間が、回路を理解し、判断できる状態のまま、AI の速さを借りて設計する。**

図面は、人間と AI が同じものを見て話すための場所です。機能を足すか迷ったら、「人間の理解と判断を助けるか」で決めます。AI が便利になるだけの機能は、必要になってから足します。

## 1. 全体像

LogicQuill は、draw.io で描いた回路図を読み取り、Verilog を生成して Icarus Verilog でシミュレーションするツールです。人間と AI は、ブラウザで開いている**同じ 1 つの図面**を扱います。

```mermaid
flowchart TB
  human(["人間"])
  ai(["AI"])
  subgraph browser["ブラウザ"]
    app["app.js<br>画面と進行役"]
    subgraph iframe["iframe"]
      drawio["draw.io<br>図面エディタ"]
      plugin["drawio-plugin.js"]
    end
  end
  cli["logicquill.py<br>AI 用コマンド"]
  subgraph server["Python サーバー（127.0.0.1）"]
    http["server.py<br>HTTP の受付"]
    assist["assist.py と core/live.py<br>AI の窓口、提案の状態"]
    common["adapters / core / simulation<br>共通の処理"]
  end
  icarus["Icarus Verilog"]
  disk[(".drawio / シナリオ .json / parts/")]

  human -->|描く| drawio
  human -->|ボタン| app
  app <--> drawio
  app <--> plugin
  plugin <--> drawio
  app <-->|HTTP| http
  ai --> cli
  cli <-->|HTTP| http
  http --> assist
  http --> common
  assist --> common
  common --> icarus
  http <--> disk
```

設計の柱は次の 5 つです。

| 方針 | 内容 |
|---|---|
| 図面が正本 | 回路の情報はすべて `.drawio` に入っている。Verilog は図面から毎回作る |
| 素の draw.io と互換 | 図面は普通の draw.io で開いても同じに見える |
| 図面と回路を分ける | 接続の検査や RTL 生成は、draw.io を知らない中間表現（IR）で行う |
| 本物の RTL で動かす | シミュレーションには部品の `.sv` をそのまま使う。JavaScript で動作をまねない |
| 決めるのは人間 | AI は提案だけを送る。図面に残すか、保存するかは人間が決める |

## 2. それぞれの役割

| 担当 | 受け持つこと | 受け持たないこと |
|---|---|---|
| **draw.io** | 図面の表示と編集、自動配線の描画、Undo/Redo、ページのタブ | 回路としての意味の判断 |
| **drawio-plugin.js** | draw.io の内部機能の呼び出し。図面の差分適用と取り消し、線の経路の読み取り、枠の表示、パレットの追加 | 回路の判断、サーバーとの通信 |
| **app.js** | 画面、操作の順番、未保存の管理、提案の表示。draw.io とサーバーの仲立ち | 図面の XML の組み立て、回路の検査 |
| **Python サーバー** | 図面の読み取りと書き換え、検査、RTL 生成、シミュレーション、ファイルの読み書き | 開いている図面の編集。新しい XML を返すだけ |
| **logicquill.py** | AI の要求を HTTP でサーバーに送り、結果を JSON で表示 | 図面ファイルの読み書き |

**編集中の図面の本体は、ブラウザの draw.io の中にあります。** サーバーは、渡された XML から結果を作って返します。サーバーが状態として覚えるのは、AI のための「開いている図面の写し」と提案だけです（[6 章](#6-ai-の経路)）。

### 2.1 Python のモジュール

| ファイル | 役割 |
|---|---|
| `install.sh`, `install.bat`, `install.py` | 準備。draw.io の `draw.war`（版とチェックサムを固定）を取得して `drawio/` に展開し、Python と Icarus を確かめる。sudo は使わない。`--command` で `~/.local/bin/logicquill` のリンク（Windows では `logicquill.cmd`）を作る。Windows で Python が証明書を確かめられないときは `curl.exe` で取る |
| `start.sh`, `start.bat` | `server.py --open` を起動する。準備が済んでいなければ `install.sh`（Windows では `install.bat`）を案内する |
| `server.py` | HTTP の受付、draw.io と画面の配信、要求の振り分け。`--open` でブラウザを開く（WSL では Windows のブラウザ） |
| `assist.py` | AI の要求の処理。提案を写しの上で実行し、検査とシミュレーションをする |
| `core/ir.py` | IR の規則。部品の一覧、暗黙のクロック接続、幅の計算、検査 |
| `core/clocks.py` | クロック系統の解析 |
| `core/exprs.py` | 式の箱と関数の箱の読み取り。式から入力と出力の名前と幅を求め、箱ごとの小さなモジュールの Verilog を作る |
| `core/fsm.py` | ステートマシンのページ。状態・遷移・default の箱を検査し（`plan`）、出力ごとの組み合わせの道（ループの Check 用）と、`case` 文のモジュールの Verilog を作る。draw.io を知らない |
| `core/timing.py` | タイミングチャートの行を、位置と値の並びに直す。重なり、抜け、右端の不ぞろいを調べる。区間の変更とクロックの展開もここで計算する。draw.io を知らない |
| `core/loops.py` | 組み合わせのループの検出。下位のページの入力から出力への道も求める |
| `core/parts.py` | 図面の隣にある `parts/`（自作部品）の読み込み |
| `core/files.py` | 図面とシナリオの読み書き、使ってよい場所の制限。ファイルはどこでも UTF-8 で読み書きし、ブラウザと AI には Windows でも `/` 区切りのパスを渡す（[Windows の決定シート](windows-decisions.md)） |
| `core/live.py` | 開いている図面の写しと提案の状態（メモリ上だけ） |
| `adapters/drawio.py` | draw.io の XML と IR の変換、図面を整える、外観更新、Check |
| `adapters/sketch.py` | 回路ではない箱、矢印、文字を読む。選択中の図形を名前に直す。回路に入れていない線を Check のために名前で言う。読むだけ |
| `adapters/timing.py` | タイミングチャートのページの読み取りと Check。行は信号名の高さで決める |
| `adapters/chartedit.py` | AI の操作（`set_wave`、`add_arrow` など）をチャートに適用。`edit.py` から呼ばれる。矢印は、つないだ変化点に付いて動かす |
| `adapters/edit.py` | AI の操作の列を図面に適用。部品の配置も決める。ステートマシン、式の箱、関数の箱の操作もここ（状態は右へ並べ、枠は名前の状態のまわりに描く） |
| `adapters/routing.py` | 部品や他の線に重なる線の引き回し |
| `adapters/symbols.py` | 部品の記号の形 |
| `adapters/rtl.py` | IR から Verilog を生成 |
| `adapters/verilog.py` | 自作部品の `.sv` と `component.json` が合うかの確認 |
| `simulation/run.py` | テストベンチの生成、Icarus の実行、波形の読み取り |
| `simulation/expect.py` | 期待値との比較 |

`core/` は `adapters/` を読み込みません。このため、draw.io 以外のエディタに替えても、IR とその規則はそのまま使えます。

## 3. データ

### 3.1 図面ファイル

普通の draw.io ファイルの図形に、`rtl_` で始まる属性を付けています。draw.io はこの属性を残すので、どちらで保存しても情報が消えません。

| 図面上のもの | 主な属性 |
|---|---|
| ポート | `rtl_kind="port"`、`rtl_name`、`rtl_direction`、`rtl_width`、`rtl_role`（クロック / リセット） |
| 部品 | `rtl_kind="instance"`、`rtl_module`、`rtl_instance`、`param_WIDTH` など |
| タイミングチャート | `rtl_kind="timing"`（見出しの箱。このページは回路として読まない）、`wave_name`、`wave_high`、`wave_low`、`wave_value`、`wave_any` |
| 部品のピン | `rtl_kind="pin"`、`rtl_pin`。部品の子の図形 |
| 線 | draw.io の `source` と `target`。線の両端の図形が接続を決める |
| ページ（`<diagram>`） | `rtl_top`（対象ページ）、`rtl_scenario`（シナリオの相対パス） |

- **接続は見た目の重なりではなく、線の両端で決まります。** 接続点の黒丸は表示だけのものです。
- **1 ページが 1 モジュールです。** ページ名がモジュール名になります。別のページに置いた部品は `rtl_page` でページの ID を覚えるので、ページ名が変わっても追えます。

### 3.2 IR（中間表現）

図面から接続だけを取り出した辞書です。検査、RTL 生成、シミュレーション、クロック解析は、これを使います。

```json
{
  "version": 1,
  "ports":     [{"name": "en", "direction": "input", "width": 1, "x": 20, "y": 90}],
  "instances": [{"name": "u_cnt", "module": "counter", "parameters": {"WIDTH": 3}, "x": 180, "y": 80}],
  "nets":      [{"name": "enable_net", "driver": "top.en", "sinks": ["u_cnt.en"]}],
  "modules":   {"half_adder": {"ports": [], "instances": [], "nets": []}}
}
```

- 端点は、ポートなら `top.名前`、部品なら `部品名.ピン名` と書きます。
- `modules` には、使っている下位ページが入ります（あるときだけ）。
- 状態遷移図のページには `fsm` が入ります: `{"states": [{"name", "outputs"}], "initial", "initials", "transitions": [{"from", "to", "label"}], "default", "problems", "frames": [{"name", "states", "depth", "transitions": [{"to", "label"}]}]}`。枠に入る状態と入れ子の深さ（`depth`）は、読み込むときに図の位置から求めます。部品は無く、ポートと `fsm` だけです。`problems` は図の側で見つけた誤り（矢印の端が状態でない、など）です。
- 座標 `x`、`y` は IR にも入りますが、回路の意味には使いません。

### 3.3 部品とシナリオ

- **部品:** `<名前>.sv`（RTL）と `component.json`（ポート、パラメータ、記号の種類）の組です。標準部品は `components/`、自作部品は図面の隣の `parts/` にあり、形式は同じです。
- **シナリオ:** 入力の値、サイクル数、期待値を書いた JSON です。ページごとに 1 つ選びます。

## 4. 共通の経路

人間の操作も AI の要求も、サーバーの中では同じ処理を通ります。**AI 専用の検査やシミュレーションはありません。**

```mermaid
flowchart LR
  xml["図面の XML"] -->|"drawio.load"| ir["IR"]
  ir -->|"resolve"| full["クロックなどを<br>補った IR"]
  full -->|"validate"| err["エラーの一覧"]
  full -->|"rtl.generate"| sv["top.sv"]
  parts["部品の .sv"] --> sim
  sc["シナリオ"] -->|"テストベンチ生成"| sim["iverilog / vvp"]
  sv --> sim
  sim -->|"VCD"| wave["波形"]
  wave -->|"expect.judge"| res["期待値との比較"]
  xml -->|"drawio.check"| warn["図面の警告"]
```

### 4.1 読み取りと検査

1. `drawio.load` が、対象ページとそこから使われる下位ページを IR にします。
2. `resolve` が、線のないクロックとリセットのピンを、その役割のポートにつなぎます。条件に合うポートが 1 つに決まらないときはエラーにします。`slice` の入力幅など、接続から決まるパラメータもここで求めます。
3. `validate` が、未接続、幅の違い、複数の駆動元、再帰、組み合わせのループ（`core/loops.py`）などを調べます。ループは、線と、部品の中の「入力からすぐ出力に伝わる道」をたどって探します。この道は、`component.json` の `comb`、無ければ「クロックがあれば無し、無ければ全部」とし、下位のページは自分の図から求めます。
   ステートマシンのページは `fsm.plan` が調べ、ループの道は `fsm.comb_paths` から求めます（ミーリの出力だけが入力に続きます）。同じ状態・同じ枠から出る矢印の条件の重なりは `verilog.overlaps` が、`fsm.module_text(probe=True)`（条件ごとに 1 ビットを書き出す形）と小さなテストベンチを Icarus で動かして調べます。
4. `drawio.check` は、これに図面の側の警告（「要整理」「読みにくい線」「外観更新で反映」）を加えます。

エラーがあると RTL は生成しません。

### 4.2 シミュレーション

`top.sv`（下位モジュールを先、`top` を最後）とテストベンチを一時フォルダに作り、使っている部品の `.sv` と一緒に `iverilog` でコンパイルして `vvp` で実行します。それぞれ 15 秒で打ち切ります。

期待値は、**各サイクルのクロックの立ち上がり直前**の値と比べます。次のレジスタが取り込む値と同じものを見るためです。

### 4.3 図面への書き込み

ツールが図面を変えるときは、人間のボタン操作でも AI の提案でも、`app.js` の `applyEdit` とプラグインの `apply` を通ります。

```mermaid
sequenceDiagram
  participant A as app.js
  participant P as drawio-plugin.js
  participant S as Python サーバー
  A->>P: getXml
  P-->>A: 今の図面 base
  A->>S: base を送る（tidy、insert、sync、proposal-view など）
  S-->>A: 変更後の図面 next
  A->>P: apply（base, next）
  Note over P: base と next の差分だけを<br>今の図面に適用
  P-->>A: 適用後の図面
  A->>S: 適用後と next を IR にして比べる
  Note over A: 接続が違えば警告
```

図面全体を読み込み直さず、差分だけを当てる理由は 2 つあります。

- **Undo が残ります。** ツールの変更は、draw.io の普通の Undo 1 回で戻ります。
- **途中の編集が消えません。** サーバーが計算している間に人間が編集しても、その編集は残ります。

接続点の黒丸の位置は、draw.io が実際に引いた線を見ないと決まりません。そのため「図面を整える」と提案の表示では、適用後に線の経路を読み直し、2 回目の変更を同じ Undo にまとめます。

ページを追加する提案だけは、適用の方法が違います。draw.io の差分適用で追加したページは、Undo しても中身が残るためです。プラグインが完成したページを挿入し、今あるページの変更と 1 つの Undo にまとめます。

## 5. 人間の経路

### 5.1 図面を描く

描く作業は draw.io の中だけで完結します。変更のたびに draw.io が `autosave` の通知を出し、`app.js` が後の処理をします。

```mermaid
sequenceDiagram
  actor H as 人間
  participant D as draw.io
  participant A as app.js
  participant S as Python サーバー
  H->>D: 部品を置く、線を引く
  D->>A: autosave（図面の XML）
  A->>S: pages、file-modules
  S-->>A: ページとモジュールの一覧
  A->>S: live（0.3 秒後。AI 用の写しを更新）
  A->>S: check（0.8 秒後）
  S-->>A: エラー、警告、クロック系統
  A-->>H: 検査の結果を表示
```

名前は `autosave` ですが、**ディスクには保存していません。** 保存は「保存」を押したときだけです。

### 5.2 ボタンの操作

| 操作 | サーバーの処理 | 図面の変更 |
|---|---|---|
| Check | `import` → `check` | なし |
| RTL 生成 | `import` → `rtl` | なし |
| シミュレーション実行 | `import` → `simulate` | なし |
| 図面を整える | `tidy` を最大 2 回 | `applyEdit` |
| 外観更新 | `sync` | `applyEdit` |
| モジュールの「置く」 | `insert` | `applyEdit` |

draw.io のパレットから部品を置くときは、サーバーを通りません。起動時や部品の読み込み時に、部品の図形を draw.io に渡してあります。

### 5.3 保存

1. 変更のあるシナリオを、ページごとに保存します。
2. 対象ページとシナリオの相対パスを図面に書き込み、図面を保存します。

開いたときの内容のハッシュを覚えておき、ディスク上の内容がそれと違えば、上書きする前に確認します。書き込みは一時ファイルを作ってから置き換えるので、途中で止まっても元のファイルが残ります。

## 6. AI の経路

### 6.1 AI が見ているもの

AI は図面のファイルを読みません。ブラウザが図面の写しをサーバーに送り（5.1 の `live`）、AI は `logicquill.py` でその写しを読みます。**保存していない編集も AI に見えます。**

写しには、人間が draw.io で選択しているものも入ります。プラグインが図形の ID を知らせ（`selection`）、`sketch.selected` が部品、ポート、ピン、配線、箱の名前に直します。画面に出る「選択」も同じ結果なので、人間は AI に何が伝わるかを確かめられます。選択は図面のファイルには残りません。

| コマンド | 動作 | 人間の画面 |
|---|---|---|
| `status`、`read`、`parts`、`check`、`sim` | 写しを読む、調べる | 変わらない |
| `try` | 提案を写しの上で実行し、検査とシミュレーションの結果を返す | 変わらない |
| `propose` | `try` と同じ処理をして、人間に送る | 提案が届く |
| `wait` | 人間の判断を待つ | 変わらない |
| `cancel` | まだ見られていない提案を取り下げる | 提案が消える |

AI は座標や XML ではなく、`add`、`connect` などの**操作の列**を書きます。位置と配線は `adapters/edit.py` が決めます。

**回路になっていない図も読めます。** `sketch.read` が、普通の箱、矢印、文字を、包含と接続の関係に直して返します（`read` の `sketch`）。両端がピンかポートにつながっていない線（構想の線）は、`drawio.wires` が回路に入れずに飛ばします。そのため Check、RTL 生成、シミュレーション、図面を整える、提案は、その線を除いた回路で動き、線は図にそのまま残ります。Check には `sketch.unwired` が、何と何をつなぐ線かを警告として出します（[決定シート](sketch-wire-decisions.md)）。状態遷移図の矢印では、draw.io がダブルクリックで作る子の文字セルも、矢印の文字の続きとして読みます。

`assist.py` は、変わるページ、新しいページに加えて、変わるページを使っている上位のページも Check します。上位のページについては、変更の前にはなかった指摘だけを返します。

`edit.py` は、同じ操作を IR の側でも計算し、書き換えた図面を読み直した結果と比べます。ステートマシン（`fsm`）、関数、式の箱の文字も比べる対象です。接続が食い違うか、触れていない部品や線が動いていれば、変更全体を取りやめます。チャートでは `chartedit.py` が同じ考え方で、信号の値の並びを比べます。

### 6.2 提案から採用まで

```mermaid
sequenceDiagram
  participant I as AI（logicquill.py）
  participant S as Python サーバー
  participant A as app.js
  participant P as drawio-plugin.js
  actor H as 人間
  A->>S: live-wait（知らせを待ち続ける）
  I->>S: propose（操作の列、説明、シナリオ）
  Note over S: 写しの上で実行し、<br>Check とシミュレーション
  S-->>I: 結果と提案の ID
  S-->>A: 提案が届いた
  A-->>H: 説明、変更の一覧、検査の結果
  I->>S: wait（判断を待つ）
  H->>A: 図面で見る
  A->>S: proposal-view（今の図面を送る）
  Note over S: 今の図面の上で、もう一度実行
  S-->>A: 変更後の図面
  A->>P: apply、highlight
  H->>A: 採用、または戻す
  A->>S: proposal-state（判断とコメント）
  S-->>I: 判断とコメント
```

「図面で見る」でもう一度実行するのは、提案が届いた後に人間が編集しているかもしれないからです。今の図面に合わなくなっていれば何も変えず、AI に `failed` と伝えます。

### 6.3 提案の状態

```mermaid
stateDiagram-v2
  [*] --> waiting: propose
  waiting --> shown: 図面で見る
  waiting --> rejected: 断る
  waiting --> cancelled: AI が取り下げ / 別の図面を開いた
  shown --> accepted: 採用
  shown --> rejected: 戻す
  shown --> failed: 今の図面に合わない
  shown --> cancelled: 別の図面を開いた
  accepted --> [*]
  rejected --> [*]
  failed --> [*]
  cancelled --> [*]
```

- `waiting` の間に新しい提案が来ると置き換わり、古いほうは `replaced` と返ります。`shown` の間の新しい提案は断ります。
- ブラウザから 45 秒間連絡がないと、閉じたとみなして `closed` と返します。

### 6.4 「戻す」

- **直後なら:** draw.io の Undo を使います。
- **その後に人間が編集していたら:** 提案の差分だけを逆向きに適用し、人間の編集を残します。
- **追加されたページを人間が編集していたら:** ページごと消えるので、先に確認します。

### 6.5 AI にできないこと

- 図面とシナリオのファイルへの書き込み（書いてよいのは、人間と合意した `parts/` の部品だけ）
- 採用の判断
- 1 つの提案で、今あるページを 2 枚以上変えること
- ページの削除、名前の変更、並べ替え

最初の 2 つのうち、`logicquill.py` に手段がないことと、ガイドで禁じていることを区別してください。AI が自分のファイル操作の機能で図面を書き換えることまでは、LogicQuill では防げません。

LogicQuill 自身は AI のサービスと通信しません。AI を動かすのは利用者です。

## 7. 2 つの経路の比較

| | 人間 | AI |
|---|---|---|
| 入口 | draw.io と画面のボタン | `logicquill.py` |
| 見るもの | ブラウザの図面 | サーバーにある図面の写し（JSON に直したもの） |
| 変更の書き方 | 図形を直接動かす | 操作の列 |
| 部品の位置 | 自分で決める | `edit.py` が決める |
| 検査、RTL、シミュレーション | 共通 | 共通 |
| 図面への適用 | draw.io の編集、またはツールの `applyEdit` | 人間が「図面で見る」を押した後に `applyEdit` |
| 保存 | できる | できない |

2 つの経路は次の 3 か所で合流します。

1. **図面:** ブラウザの中の 1 つだけ。
2. **検査とシミュレーション:** `adapters`、`core`、`simulation`。
3. **図面への書き込み:** `applyEdit` とプラグインの `apply`。

## 8. 通信

### 8.1 app.js と draw.io

同じ iframe に、2 種類のメッセージを `postMessage` で送っています。

| 種類 | 形 | 用途 |
|---|---|---|
| draw.io 標準の埋め込み機能 | JSON の文字列 | `configure`（パレットの登録）、`load`、`autosave`、`save` |
| プラグイン | `{rtl: {id, op, ...}}` のオブジェクト | `getXml`、`apply`、`applied`、`revert`、`routes`、`highlight`、`palette`。プラグインからの知らせは `ready` と `selection` |

プラグインは draw.io の公開されていない機能も使います。そのため、draw.io を更新したらブラウザテストでの確認が必要です。動作を確認した版は v32.8.3 です。

プラグインを変えたら、`drawio-plugin.js` の `VERSION` と `app.js` の `PLUGIN` を一緒に上げます。版が違うと、`app.js` はそのことを画面に出し、編集できない状態のまま止まります。

### 8.2 HTTP API

すべて `/api/` の下にあり、主なものは次のとおりです。

| 分類 | API |
|---|---|
| 図面を読む | `import`、`pages`、`file-modules`、`check` |
| 図面を変える（XML を返す） | `tidy`、`sync`、`insert`、`proposal-view`、`proposal-dots` |
| 生成と実行 | `rtl`、`simulate` |
| ファイル | `files`、`open-drawing`、`save-drawing`、`open-scenario`、`save-scenario` |
| 部品と記号 | `library`、`parts`、`part-draft`、`symbol`、`register-symbol` |
| AI との連携（ブラウザ側） | `live`、`live-wait`、`proposal-state` |
| AI との連携（AI 側） | `assist` の 1 つだけ |

ブラウザは要求ごとに図面のパスを付けます。サーバーはその隣の `parts/` を、その要求の間だけ部品の一覧に加えます。

## 9. 安全と制限

- サーバーは 127.0.0.1 だけで待ち受けます。`Host` と `Origin` を調べ、ほかの Web サイトからの要求を断ります。ログインの仕組みはないので、ネットワークに公開しないでください。
- ブラウザには、外部のサーバーへの通信を禁じる設定（CSP）を送ります。
- 図面とシナリオを読み書きできるのは、ホームフォルダ、`--projects`、`--allow` の中の `.drawio` とシナリオの `.json` だけです。
- 部品の Verilog は、シミュレーション中に `$fopen` などでファイルを読み書きできます。人から受け取った `parts/` は、動かす前に中身を確かめてください。
- 信号の幅は 1〜64 ビット、シミュレーションは 1〜200 サイクルで、テストベンチが動かすクロックは 1 つです。ページのモジュールはパラメータを持てません。
- 提案と図面の写しはメモリにしかありません。サーバーを止めると提案は消えます。図面の写しは、ブラウザが開いていれば再起動の後に送り直されます。

## 10. 変更するときの手引き

| したいこと | 見る場所 | 主なテスト |
|---|---|---|
| 標準部品を足す | `components/<名前>/` | `tests/test_v090.py`（`comptest.py` を使用） |
| 検査の規則を変える | `core/ir.py` の `validate_flat` | `tests/test_core.py` |
| RTL の書き方を変える | `adapters/rtl.py` | `tests/test_icarus.py` |
| 図面の整え方を変える | `adapters/drawio.py` の `tidy`、`adapters/routing.py` | `tests/test_v120.py`、ブラウザテスト |
| AI の操作を足す | `adapters/edit.py`、`docs/ai-guide.md` | `tests/test_v130.py`、`tests/fuzz_edit.py` |
| 提案の流れを変える | `assist.py`、`core/live.py`、`app.js` | `tests/test_v130.py`、`tests/test_v150.py`、`tests/test_v160.py`、ブラウザテスト |
| draw.io との連携を変える | `frontend/drawio-plugin.js` | `tests/browser/undo.test.mjs` |

過去の設計判断とその理由は、[v0.9](v0.9-decisions.md)、[v1.0（階層）](v1.0-hierarchy-decisions.md)、[v1.1（自作部品）](v1.1-parts-decisions.md)、[ステートマシン](fsm-function-decisions.md)、[タイミングチャート](timing-chart-decisions.md) の決定シートと [CHANGELOG.md](../CHANGELOG.md) にあります。

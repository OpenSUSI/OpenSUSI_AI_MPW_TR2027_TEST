# OpenSUSI/OpenSUSI_AI_MPW_TR2027_TEST

[English](./README.md) | **日本語**

**Aggregation-Site-First AI チップ設計 & MPW シャトルプラットフォーム（TR-1um 1.0 µm テストシャトル）**

本リポジトリは、`OpenSUSI_AI_MPW_TR2027_TEST` シャトルの**単一エントリポイント**です。**OpenSUSI × Google Aggregation-Site AI アーキテクチャ**（キーレス GCP WIF / ADC による `agy` ヘッドレス CLI）と、公式 **8×8 TR-1um MPW レチクル組上げフロー**（`OpenSUSI/TR-1um` `v2.2701.0`、固定コンテナ `ghcr.io/opensusi/opensusi-eda:v0.5.0`）を統合しています。

---

## MPW シャトル配置マップ（8×8 レチクル = 20 mm × 20 mm）

下のインタラクティブ SVG マップの各タイルをクリックすると、該当デザインのディレクトリ（または空き枠の新規チップ設計 Issue）へ直接移動できます：

![MPW Layout](./USERS.svg)

- 参加者・座標の詳細一覧: [USERS.md](./USERS.md)
- 最新 8×8 集約レチクル & 各チップ別 GDSII ダウンロード: [`aggregate-current` Release](https://github.com/OpenSUSI/OpenSUSI_AI_MPW_TR2027_TEST/releases/tag/aggregate-current)（`ALL_GDSII_MDP.gds`, `tr_1um_<project_id>.gds`, `IP62_<project_id>.gds`）

---

## 2 つの提出方式（Method 1 / Method 2）

いずれの方式も **https://www.opensusi.org/mpw-submission** から確定注文（`orderId` + `couponCode`）を紐付けて提出し、`designs/ord_<order_id>/` 配下へ統一配置されます（`project_id` 衝突ゼロ／締切前なら同一 `order_id` で何度でも追加枠を消費せずクリーン差し替え可能）：

1. **Method 1 — Custom GDSII（標準 / テンプレート方式）**:
   - [`OpenSUSI/TR-1um_MPW_template_2027`](https://github.com/OpenSUSI/TR-1um_MPW_template_2027) からご自身の設計リポジトリを作成し、RTL またはフルカスタム／アナログ回路を設計します。
   - CI が通過した GitHub Actions Run URL（`GDSII_MDP` および任意で `GDSII_drawing` を含む）を **https://www.opensusi.org/mpw-submission** から提出します。
2. **Method 2 — AI Assisted（オプション / GitHub Issue 方式）**:
   - **https://www.opensusi.org/mpw-submission** で **AI Assisted** を選択し、確定注文と GitHub アカウントを紐付けて AI 設計機能を有効化します。
   - 本リポジトリで **`New TR-1um Chip Design`** Issue（`chip-design` ラベル）を起票します。設計修正・反復は Issue 上で `/agy <指示内容>` とコメントします。
   - 全 10 ゲート PASS（`summary.json` = `PASS`）となり、各ステージ成果物・GDSII を確認できたら、**https://www.opensusi.org/mpw-submission** で PASS 済み Issue を選択して **Submit** を押します。

---

## AI-Agent 利用制限：DryRun vs. 本番（Production）

AI チップ設計（`1. AI Chip Design`）は確定注文単一ゲートで制御され、検証用の **DryRun シャトル** と製造用の **本番シャトル** で利用制限を分離しています。

| 項目 / ガードレール | DryRun シャトル (`shuttle.dry_run: true`) | 本番シャトル (`shuttle.dry_run: false`) | 制御元 |
| :--- | :--- | :--- | :--- |
| **利用対象（注文状態）** | DryRun 確定注文（申込時に自動確定され `orderId` + `couponCode` 即発行） | 本番の確定注文のみ *(見積中 `applied`・カード 10 日猶予 `reserved` は利用不可)* | OpenSUSI MPW Portal |
| **1 日あたりの AI 起動回数（JST / 1 枠）** | **3 回 / 日** | **10 回 / 日** | OpenSUSI MPW Portal（Firestore） |
| **累計 AI 起動回数（1 枠）** | **累計 10 回まで** | **累計上限なし** *(日次上限あり)* | OpenSUSI MPW Portal（Firestore） |
| **Stage 0 (`AI_trials`) 内部試行回数上限** | **最大 3 回 / ラン** | **最大 8 回 / ラン** | `tools/versions.yaml` & `run_agy_cli.py` |
| **Stage 0 (`AI_trials`) タイムアウト** | **12 分**（watchdog `900 秒`） | **25 分**（watchdog `1800 秒`） | `tools/versions.yaml` & `run_agy_cli.py` |
| **1 ランあたりトークン上限** | **2,000,000 tokens / ラン** | **2,000,000 tokens / ラン** | `tools/versions.yaml` (`max_total_tokens`) |
| **63 タイル枠・製造有無** | 検証専用（製造なし）。63 枠超過時は Tile 1 から上書き（wrap-around） | 製造対象。63 枠を厳格チェック *(既存マージ済み `order_id` の締切前再提出は許可)* | `shuttle/shuttle.yaml` & `shuttle_slots.py` |
| **注文 PR マージ方式** | `auto_merge_orders: true`（3 チェック PASS 後に完全自動マージ） | 運用方針に応じ設定（手動レビュー `false` または自動 `true`） | `shuttle/shuttle.yaml` |

> [!NOTE]
> シャトルごとの AI 設計有効化（`allow_ai_issue`）および日次・累計クォータは、OpenSUSI MPW Portal 側で再デプロイなしに動的変更できます。Stage 0 の内部試行上限は [tools/versions.yaml](./tools/versions.yaml) でバージョン固定管理されています。

---

## 自動ワークフロー & 6 ステージ AI 設計パイプライン

| ワークフロー表示名 | ファイル | 役割 |
| :--- | :--- | :--- |
| **1. AI Chip Design** | `.github/workflows/01-design-agent.yml` | `chip-design` Issue の起票または `/agy <指示>` コメントをトリガーに、ブランチ `design/issue-<N>-<slug>` 上で 6 ステージ設計・検証を実行 |
| **2. Order Submission (Wix -> PR)** | `.github/workflows/01c-promote-order.yml` | `https://www.opensusi.org/mpw-submission` から起動され、PASS 済み AI Issue または Custom GDSII Run URL を正式 PR（`order/ord_<id>`）へ昇格 |
| **3. PR Verification & Sign-Off** | `.github/workflows/02-pr-signoff.yml` | ブランチ保護必須チェック：`path-governance`、`entitlement-check`（`firestore_strict`）、決定論的 `cleanroom-signoff` |
| **4. 8x8 Shuttle GDSII Assembly** | `.github/workflows/03-shuttle-assemble.yml` | Tile 0（`IP62_wladek60.gds` TEG）、各ユーザーチップ（ロゴ＋XY マーク付き）、空き枠（`GDSII_FILL.gds`）を `ALL_GDSII_MDP.gds` へ組上げ、`aggregate-current` Release へ公開 |

### `1. AI Chip Design` の 6 ステージ構成
- **Stage 0 — `AI_trials`**（`_stage-0-ai-trials.yml`）: 新規 `opensusi-eda:v0.5.0` コンテナ内で、`AGENTS.md`・`tools/versions.yaml`・`.agents/skills/<tool>/SKILL.md` を参照しながらヘッドレス `agy`（`gemini-4-neon`、キーレス GCP WIF / ADC）が自律設計探索を実行。*(なお `opensusi-eda:v0.5.0` には **Google XLS** `v0.0.0-11466-gcce2140a2` も同梱されており、基本ワークフローには含めず、ユーザーや AI エージェントの指示に応じてオンデマンドで DSLX 高位合成に利用できます。詳細は [`.agents/skills/xls/SKILL.md`](./.agents/skills/xls/SKILL.md) 参照。)*
- **Stage 1 — `RTL_sim`**（`_stage-1-rtl-sim.yml`）: エアギャップ環境（`--network=none`）でスキーマ・ピン配置検証と `iverilog` RTL シミュレーションを実行。
- **Stage 2 — `Mapping`**（`_stage-2-mapping.yml`）: エアギャップ環境で `Yosys` 論理合成・TR-1um 標準セルマッピングおよびゲートレベルシミュレーションを実行。
- **Stage 3 — `PnR`**（`_stage-3-pnr.yml`）: エアギャップ環境で `tr1um_place` 12-row フロアプラン・配置および `OpenROAD` グローバル／詳細配線を実行。
- **Stage 4 — `GDSII`**（`_stage-4-gdsii.yml`）: エアギャップ環境で `KLayout` DEF→GDS 組上げおよび階層 LVS リファレンス SPICE を生成。
- **Stage 5 — `Verification`**（`_stage-5-verification.yml`）: エアギャップ環境で MPW Precheck（`FILL1=0`）・フルチップ DRC・厳格 LVS・MDP/IP62 Mask DRC・OpenSTA を実行し、成果物エクスポートとスコアカード報告を実施。

---

## 各設計ディレクトリ（`designs/<project_id>/`）の出力と Release 直リンク

重いバイナリ `.gds` は Git 履歴へのコミットを禁止（`.gitignore` + `check_pr_policy.py`）し、GitHub Actions Artifacts および [`aggregate-current`](https://github.com/OpenSUSI/OpenSUSI_AI_MPW_TR2027_TEST/releases/tag/aggregate-current) Release で配布します：

- **AI Assisted（`ai_issue` / RTL）案件**:
  - `rtl/`, `constraints/`, `verification/testbench/`, `docs/design-spec.md`, `design.yaml`
  - `netlist/<top>_gl.v`・`<top>_syn.v`（Stage 2 Mapping 後のゲートレベル Verilog ネットリスト）
  - `spice/tr_1um_<project_id>.cir`（Stage 4 LVS リファレンス SPICE）
  - `reports/summary.json`（全 10 ゲート検証結果 & PPA メトリクス）
  - `gds/README.md`（`aggregate-current` Release 上の `tr_1um_<project_id>.gds`・`IP62_<project_id>.gds`・`ALL_GDSII_MDP.gds` へのワンクリック直リンク一覧）
- **Template Custom GDSII（`custom_url`）案件**:
  - `design.yaml`, `docs/design-spec.md`, `submission.json`（提出元 Actions Run URL）、および `gds/README.md`（正規化済み `IP62_<project_id>.gds` / `tr_1um_<project_id>.gds` への Release 直リンク）。ソース・ネットリストは集約リポジトリへ持ち込みません。

---

## ローカル検証クイックスタート

```bash
# 1. スキーマ & 16 ピン OSS_FRAME_GIO ピン配置の事前検証
python3 platform/scripts/validate.py --project designs/poc_alu4 --stage pre

# 2. 全 10 ゲート RTL-to-GDS + Sign-Off + IP62 MDP 一括実行
bash platform/flow/run_all.sh --project designs/poc_alu4

# 3. 公式 8x8 TR-1um MPW シャトル GDSII + USERS.svg + USERS.md 組上げ
klayout -b -r platform/scripts/assemble_shuttle.py
```

ローカル出力先（`output/` 配下は `.gitignore` 対象）：
- 個別 Drawing GDSII: `output/<project_id>/gds/tr_1um_<project_id>.gds`
- 個別 IP62 Mask GDSII: `output/<project_id>/gds/IP62_<project_id>.gds`
- 8×8 シャトル全体 GDSII: `output/shuttle/ALL_GDSII_MDP.gds`

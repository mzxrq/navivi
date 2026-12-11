# Navivi 検証済みリファクタリング・バグ修正・軽量化指示書

本ドキュメントは、コードベース全体（フロントエンド・ドキュメント・Rust コア・Python バックエンド・外部アドオン）の実コード精査に基づいて作成した、実装エージェント（Claude 等）向けの修正・リファクタリング指示書です。

既存の設計意図・動作・テスト互換性を壊さないよう、各タスクは完了条件と検証方法を含めて段階的に構成しています。

---

## フェーズ 1：高優先度の不具合修正・セキュリティ・プロセス安全性

ユーザーのデータ破損・描画崩れ・セキュリティリスクに直結する項目です。最初に着手してください。

### 1.1 `finale_step.py` の HUD 余白判定の統一
* **対象:** `src-tauri/src-python/services/vdoprocessing/videopipeline/finale_step.py`
* **問題:** `render_finale_clip()` 内の `room_for_hud` が `layout.read(project_dir) is not None` のみをチェックしており、`settings.hud` だけを持つプロジェクト（`hud.json` ファイルを持たないケース）で `_overview_hud()` が HUD を描画するにもかかわらずマップ画角に余白が確保されず、ルートと HUD パネルが重なる。
* **修正:** `room_for_hud` の判定を `_overview_hud()` と同じ基準（`storyboard.finale(settings).hud == "overview"` かつ `layout.project_hud(project_dir, settings, "") is not None`）に統一する。
* **検証:** `hud.json` なし・`settings.hud` のみ設定したプロジェクトでフィナーレ描画を呼び出し、マップの bounding box に上下バンド余白が確保されること。

### 1.2 `page_compose.py` の FFmpeg concat リスト書き出し統一
* **対象:** `src-tauri/src-python/services/vdoprocessing/videopipeline/page_compose.py`
* **問題:** `_banner_list()` が `f"file '{(folder / f).as_posix()}'"` を直接フォーマットしているため、パスにシングルクォート（`'`）が含まれると FFmpeg concat demuxer が構文エラーで失敗する。
* **修正:** 既存の `services/ffconcat.py`（または同一のエスケープ関数）を使って concat リストを生成するように統一する。
* **検証:** シングルクォートを含む一時ディレクトリ名で `_banner_list()` を実行し、正しくエスケープされた `.txt` が生成されること。

### 1.3 共有プロジェクト（`.nvv`）書き出し時の API キー除去漏れ確認
* **対象:** `src-tauri/src/project_files.rs`
* **問題:** `scrub_map_keys` が `mapbox_api_key` と `ors_api_key` を除去しているが、`src/services/apiKeys.ts` で管理される `mapillary_api_key` が除去対象に含まれているか要確認。
* **修正:** `scrub_map_keys` の除去対象リストに `mapillary_api_key` を確実に追加し、テストケースにも含める。
* **検証:** `cargo test` で 3 種類のキー（`mapbox_api_key`, `ors_api_key`, `mapillary_api_key`）すべてが書き出し JSON から除去されることを確認。

### 1.4 外部ダウンロードの HTTPS 化と SHA-256 検証の徹底
* **対象:**
  * `src-tauri/src-python/services/localization/jmnedict.py`
  * `addons/irodori/main.py`
  * 共通ヘルパー（例：`services/downloads.py` の新設または既存統合）
* **問題:**
  * `jmnedict.py` の `SOURCE_URL` が平文 HTTP（`http://ftp.edrdg.org/...`）であり、SHA-256 検証がない。
  * `addons/irodori/main.py` の `fetch_zip()` / `unpack_source()` に SHA-256 検証および Zip Slip 防止の展開先パス検証（`target.resolve().is_relative_to(directory.resolve())`）がない。
  * `.part` ファイル経由のアトミック保存＋SHA-256 検証ロジックが `upscale_step.py` と `addons/ltx/main.py` に重複している。
* **修正:**
  1. アトミックダウンロード＋SHA-256 検証を行う共通関数を作成し、`upscale_step.py`・`addons/ltx/main.py`・`addons/irodori/main.py`・`jmnedict.py` から利用する。
  2. `jmnedict.py` の取得先を HTTPS ミラー＋固定 SHA-256 ハッシュ検証に変更する。
  3. `unpack_source()` に展開先のディレクトリトラバーサル検証を追加する。

### 1.5 Rust 側のプロセス終了管理とアップデータ安全性の補強
* **対象:**
  * `src-tauri/src/commands/updater.rs`
  * `src-tauri/src/commands/python.rs`
  * `src-tauri/src/lib.rs`
* **修正:**
  1. `updater.rs` の `busy()` 内で `BlueprintState` に加え、`crate::commands::render::export_running()` と `crate::runtime::installing()` も確認し、動画エクスポート中や初回 Python 環境構築中にアップデータがアプリを終了させないようにする。
  2. `python.rs` の `run_python_utility` は並列実行を許容したまま、起動中の子プロセス PID 一覧（例：`utility_pids: Mutex<Vec<u32>>`）を `BlueprintState` に記録し、正常終了時にリストから削除する。`lib.rs` のアプリ終了フックで残存 PID に `runtime::kill_pid_tree` を呼び出し、終了時に `tts_voice_preview` や `addon_install_catalog` が孤立プロセスとして残るのを防ぐ。

### 1.6 カタログリポジトリ URL の整合確認
* **対象:** `src-tauri/src-python/services/addons/catalog.py`
* **確認・修正:** `INDEX_URL` と `RELEASES` が現在 `AnpTeam/navivi-addons` を向いている。公開先組織・アカウント（`mzxrq/navivi-addons` 等）に合わせて定数を更新する。

---

## フェーズ 2：初回セットアップ容量（約 800 MB）の大幅削減

初回環境構築時のダウンロード時間とディスク使用量を削減します。

### 2.1 `maptile.py` の `contextily` 依存の置換
* **対象:**
  * `src-tauri/src-python/services/mapfetcher/maptile.py`
  * `src-tauri/src-python/requirements-runtime.txt`
* **背景:** 動画本体のオーバービュー描画はすでに deck.gl（3D マップ）へ移行済みであり、`maptile.py` のラスタータイル取得（`TileDownloader`）はレイアウトプレビュー（`recap_frame` / `test_overview_map`）や 2D フォールバック用途に限られている。しかし `contextily` 1 つのために、`matplotlib`・`rasterio`・`geopy`・`joblib`・`mercantile`・`xyzservices`・`contourpy`・`kiwisolver`・`affine` が `requirements-runtime.txt` に引きずり込まれている。
* **修正:**
  1. `maptile.py` 内の Web Mercator タイル座標計算（XYZ タイル番号算出・Web Mercator extent `(west, east, south, north)` 算出）とタイル取得・`Pillow` による結合を標準ライブラリ＋既存の `httpx` / `Pillow` で実装し、`import contextily` を削除する。
  2. `helpers.py` の `_project_route_to_pixels` が前提としている `(west, east, south, north)` の extent 規約を完全に維持する。
  3. `requirements-runtime.txt` から `contextily` およびそれにのみ依存していた上記パッケージ群を削除する（`fonts.py` が直接使用する `fonttools` は残す）。
* **検証:**
  * `test_overview_map` および 2D レンダリングモード（`use_pydeck_pedestrian=false`）の既存テストがすべてパスすること。
  * 新規 venv 構築時のパッケージ総容量が大幅に削減されること。

### 2.2 音声認識（`faster-whisper`）のオンデマンド化準備
* **対象:**
  * `src-tauri/src-python/services/localization/cue_alignment.py`
  * `src-tauri/src-python/services/localization/japanese_words.py`
  * `src-tauri/src-python/services/localization/name_check.py`
* **問題:** `cue_alignment.py` が `japanese_words._tagger()` と `name_check._model()` というプライベート関数を直接参照しており、将来 `faster-whisper` をオンデマンド導入へ切り出す際の障壁になっている。
* **修正:** `japanese_words` と `name_check` に公開関数を用意し、`cue_alignment.py` からのプライベート関数アクセスを解消する。

---

## フェーズ 3：アドオン SDK 境界の保護とモジュール分割

`docs/ADDON_PLAN.md` および `PYTHON_BACKLOG.md` に沿った保守性向上タスクです。

### 3.1 外部アドオンからのプライベート API 参照の解消
* **対象:**
  * `addons/ltx/main.py`
  * `addons/irodori/main.py`
  * `src-tauri/src-python/services/addon_sdk/`
  * `src-tauri/src-python/tests/addons/test_sdk.py`（新規または拡張）
* **問題:** `addons/ltx/main.py` が `ComfyUII2VClient._SERVER_DIR`・`client._submit()`・`client._wait_for_result()` を、`addons/irodori/main.py` が `voices._sha256()` を直接呼んでいる。コアの内部リファクタリングでサードパーティ製 `.nvv.addon` が破壊される原因になる。
* **修正:**
  1. `addons/` 配下の全 `.py` ファイルの AST を検査し、`services.addon_sdk` 以外（またはホワイトリスト外）の内部モジュールや `_` 始まりの属性アクセスを検知する自動テストを追加する。
  2. ComfyUI ジョブ実行・モデル保存先解決・SHA-256 ハッシュ計算・検証付きダウンロードを `addon_sdk` 側の公開ヘルパー／コンテキスト API へ昇格させ、`addons/ltx` と `addons/irodori` をそちらへ切り替える。

### 3.2 Python バックエンドの責務分離・重複統合
* **3.2.1 隠れ状態とシングルトン依存の解消:**
  * `services/localization/route_brief.py`：`stopby_holds` が関数属性（`.names`, `.facts`, `.places`）にミュータブル状態を書き込んでいる箇所を `NamedTuple` または `dataclass` の戻り値へ変更する。
  * `services/vdoprocessing/videopipeline/sub_course_step.py`：`JobConfigManager` の切り替えを `try ... finally` で確実に復元するように保護し、併せて `maplanguage.py` や `cli/` での暗黙のシングルトン参照を減らす。
  * `services/vdoprocessing/videopipeline/audio_step.py`：モジュールグローバル変数 `_ROUTE_ONLY_LEGS` を引数渡しへ移行する。
* **3.2.2 幾何ユーティリティの統合:**
  * `gpscalculator.py`・`mapfetcher.py`・`mapgeometry.py`・`route_brief.py`・`leg_script.py` に散在している Haversine 距離計算・Douglas-Peucker 簡略化・Web Mercator 変換を 1 つの純粋関数モジュールへ集約し、既存モジュールからは再エクスポートして後方互換を維持する。
* **3.2.3 肥大化ファイルの分割:**
  * `services/localization/overview_script.py`：予算配分計算・ウォーク/コース台本ビルダー・Ollama 通信を 3 モジュールへ分割する。
  * `services/vdoprocessing/videopipeline/page_compose.py`：セクション合成グラフ構築部分を独立モジュールへ切り出す。
  * `src-tauri/src-python/main.py`：35 個超の `if/elif` 分岐をコマンド名 → ハンドラ関数の辞書ディスパッチへ整理する。
  * `services/cli/voice_commands.py`：`comfyui_install` と `ollama_install` を独立した `install_commands.py` へ分離する（`main.py` のコマンド名は互換維持）。

### 3.3 `pinimage.py` のパフォーマンス・メモリ改善
* **対象:** `src-tauri/src-python/services/mapfetcher/pinimage.py`
* **修正:**
  * `_sprites` キャッシュに上限（LRU 等）を設ける。
  * カスタム SVG ピンが複数ある場合、1 枚ごとに Playwright の Chromium を起動・終了するのではなく、1 バッチ内で 1 ブラウザインスタンスを使い回してラスタライズする。

### 3.4 Linux（`.deb`）ビルド向けフォント処理の OS 分岐
* **対象:**
  * `src-tauri/src-python/services/localization/fonts.py`
  * `src-tauri/src-python/services/localization/google_fonts.py`
* **問題:** `WINDIR` / `LOCALAPPDATA` や `ctypes.windll.gdi32`・`winreg` に無条件で依存しており、Linux（`tauri.deb.conf.json`）で動作しない。
* **修正:** `sys.platform == "win32"` で分岐し、Linux では `~/.local/share/fonts`（および `/usr/share/fonts`）の走査と `fc-cache -f` による登録を行う実装を追加する。

---

## フェーズ 4：フロントエンドのコンポーネント分割と状態管理整理

既存の画面仕様・UI デザイン・テストを一切変えずに構造のみを整理します。

### 4.1 肥大化コンポーネントの分割
1. **`src/components/settings/SettingsModal.tsx`（約 1,400 行超）:**
   * タブごとのパネル（一般・AI モデル・音声・映像/演出・アドオン・ショートカット等）を `src/components/settings/tabs/` 配下の独立コンポーネントへ分割する。
2. **`src/features/map/components/MapArea.tsx`（約 1,200 行超）:**
   * マップ初期化・マーカー同期・ルート描画・計測ツール・クリック処理等をカスタムフック（`useMapMarkers.ts`, `useRouteLayer.ts` 等）およびサブコンポーネントへ抽出する。
3. **`src/features/editor/components/EditorLayout.tsx` と `EditorWorkspace.tsx`:**
   * プロパティインスペクタ（テキスト・画像・音声・トランジション各セクション）を `src/features/editor/components/inspector/` 配下へ分割する。

### 4.2 `App.tsx` のグローバル状態整理
* **対象:** `src/App.tsx`（約 1,100 行超・50 個近い `useState`）
* **修正:** 関連する状態群をドメイン別カスタムフック（`useProjectLifecycle.ts`, `useRenderPipeline.ts`, `useDialogState.ts`, `useWorkspacePanels.ts`）へ抽出し、`App.tsx` をレイアウト結合とトップレベルルーティングに専念させる。

### 4.3 `projectSave.ts` のデバウンス処理の簡素化
* **対象:** `src/services/projectSave.ts`
* **修正:** 4 重になっている保存デバウンス／直列化ロジックを、単一のシリアライズ保存キュー（`latestPayload` 保持＋現在進行中 `Promise` 待機）に整理し、テストで連打時の最終状態一致を保証する。

---

## 完了基準（Definition of Done）

1. **既存テストの完全通過:**
   * フロントエンド：`npm test`（Vitest）および `npm run build`（TypeScript 型チェック含む）がエラー 0 で通ること。
   * Python：`pytest` がすべてパスし、フェーズ 3.1 で追加するアドオン SDK 境界テストもパスすること。
   * Rust：`cargo test` がすべてパスすること。
2. **後方互換性の維持:**
   * 既存のプロジェクトフォルダ（`job_config.json`, `timeline.json`, `.navivi/` 配下のキャッシュ）および `.nvv` アーカイブがそのまま読み込めること。
   * CLI コマンド名（`main.py` の第 1・第 2 引数体系）および Tauri コマンド名を変更しないこと。
```

これまでの調査結果をもとに、優先度順の修正指示書を `navivi_remediation_plan.md` にまとめました。

特にすぐ着手して効果が高いのは、**フェーズ 1 の不具合修正（`finale_step.py` の HUD 余白不整合、`page_compose.py` のシングルクォート問題、`updater.rs` / `python.rs` のプロセス管理）**と、**フェーズ 2 の `contextily` 脱却（初回セットアップの大幅軽量化）**です。このままエージェントへの作業指示書としてお使いいただけます。
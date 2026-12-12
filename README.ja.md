# SaaS マルチテナント・マルチアプリケーション ID プラットフォーム Django 版

[English](README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | 日本語

SaaS マルチテナント・マルチアプリケーション ID プラットフォーム Django 版（`saas-identity-platform-django`）——システムの一文による位置づけ（未定）。

本リポジトリは『（書籍情報未定）』のケース（未定）の実行可能な伴走プロジェクトであり、書籍コードブロックの **source of truth** です。

## クイックスタート

```bash
# django スタックに合わせて実際のコマンドに置き換えてください
npm install        # 依存パッケージのインストール
npm test           # 全量テスト（キーなし / Docker なし / ネットワークなしで実行可）
npm run dev        # ローカル開発
npm run build      # 本番ビルド
```

## 機能

コア機能を項目ごとに記述します（`docs/functions/function-tree.md` 参照）。

## 技術スタック

| 技術 | バージョン |
| :--- | :--- |
| __STACK_DESC_LINE__ | |

> 依存パッケージのバージョンは `version-lock.json` の `version_lock` と一致させており、lock 外のライブラリは導入しません。

## 関連書籍と章マッピング

| 章 | トピック | 対応ソースファイル |
| :--- | :--- | :--- |
| （未定） | | |

## クイックリンク

- [CLAUDE.md](CLAUDE.md) — 開発規約とコーディング規範
- [系统架构.md](docs/ARCHITECTURE.md) — 構成 / 境界 / データフロー / 意思決定
- [功能规格.md](docs/functions/function-tree.md) — 機能名・説明・受け入れ基準
- [今後の開発計画](PLAN.md) — TODO とイテレーション方針
- [更新履歴](CHANGELOG.md) — バージョン変更履歴

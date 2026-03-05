# Clash Subscription Manager (MVP)

本项目是一个本地 GUI 工具骨架，用 JSON 文件管理 Clash 订阅与组合订阅。

## 功能（当前骨架）
- 单条订阅管理：新建/删除/修改/刷新（保存到 `data/subscriptions.json`）
  - 支持“节点名前缀”，刷新后该订阅节点名会自动加前缀
  - 支持按订阅设置“拉取时使用代理”，可与全局网络设置组合使用
- 组合订阅管理：新建/删除/修改，且从已有单条订阅中多选组成（保存到 `data/combo/*.json`）
- 节点缓存读取与组合合并（读取 `data/cache/*.json`）
- 导出组合为 Clash YAML（输出到 `exports/*.yaml`）
- 拉取代理设置保存（`data/config.json`）
- 内置 HTTP 服务：每个组合订阅可通过独立 URL 访问，默认输出 Clash YAML
  - 可选仅本机访问（`127.0.0.1`）或允许局域网访问（`0.0.0.0`）
  - 局域网模式支持扫描多个本机IP，并选择用于对外分享的地址
  - `GET /health`
  - `GET /combo/{combo_id}.yaml`
- 订阅解析格式：
  - Clash YAML（`proxies`）
  - URI 列表（明文或 base64）：`ss://`、`vmess://`、`trojan://`、`vless://`

说明：不同机场的订阅格式差异很大，当前实现优先覆盖常见格式，无法识别的协议会被忽略。

## 安装
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

说明：为了更完整枚举多网卡 IP，项目使用 `psutil`。

## 运行
```bash
python app.py
```

## 缓存文件格式示例
`data/cache/sub_xxx.json`
```json
{
  "sub_id": "sub_xxx",
  "fetched_at": "2026-03-05T12:00:00",
  "proxies": [
    {
      "name": "node-a",
      "type": "ss",
      "server": "1.2.3.4",
      "port": 443,
      "password": "abc",
      "cipher": "aes-128-gcm"
    }
  ],
  "source_meta": {}
}
```

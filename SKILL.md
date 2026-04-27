# WeChat 公众号增强型 Skill

> 专为微信公众号生态设计的深度搜索、内容解析与真实性鉴别工具集。

## 概述

微信公众号是一个相对封闭的生态，其内容不像普通网页那样容易被通用搜索引擎索引。本 Skill 赋予 Agent 穿透公众号内容壁垒的能力，涵盖深度搜索、信源筛选、真实性鉴别、结构化提取和时效性监测。

## 核心能力

| 模块 | 能力 | 说明 |
|------|------|------|
| 🔍 深度搜索 | 多维组合查询 | 支持公众号名称 + 关键词 + 时间段组合检索 |
| 🛡️ 真实性鉴别 | 账号画像 + 洗稿检测 + 情感分析 | 多维度评估内容可信度 |
| 📊 结构化提取 | 招聘/学术/政策信息提取 | 将非结构化文本转化为结构化数据 |
| ⏰ 时效性监测 | 自动过期检测 | 屏蔽失效招聘，确保信息新鲜度 |
| ✅ 交叉验证 | 学术/企业资质校验 | 联动外部数据库验证事实 |

## 依赖

- Python 3.10+
- 依赖包见 `requirements.txt`
- 可选 API Keys（在 `config/settings.yaml` 中配置）

## 安装

```bash
cd <skill_directory>
pip install -r requirements.txt
cp config/settings.example.yaml config/settings.yaml
# 编辑 config/settings.yaml 填入 API Keys
```

## 使用流程

### 1. 搜索文章

```bash
python scripts/search.py --keyword "钙钛矿电池" --days 7 --source academic
python scripts/search.py --account "腾讯招聘" --days 30 --source recruitment
python scripts/search.py --keyword "低空经济 补贴" --region "上海" --source policy
```

### 2. 解析文章内容

```bash
python scripts/parse.py --url "<公众号文章URL>" --mode full
python scripts/parse.py --url "<URL>" --mode recruitment  # 招聘信息提取
python scripts/parse.py --url "<URL>" --mode academic     # 学术信息提取
```

### 3. 验证与评分

```bash
python scripts/verify.py --url "<URL>" --check all
python scripts/verify.py --doi "10.1234/example" --check citation
python scripts/verify.py --company "腾讯科技" --check enterprise
```

### 4. 批量处理

```bash
python scripts/batch.py --input results.json --actions parse,verify,deduplicate
```

## 典型场景

### 学术科研检索

```
用户: "钙钛矿电池"最近一周的公众号解读

执行逻辑:
1. search.py --keyword "钙钛矿电池" --days 7 --source academic
2. 优先检索白名单学术号（能源实验室、Nature中文号等）
3. parse.py 提取 DOI、核心结论
4. verify.py 通过 Semantic Scholar 验证论文真实性

交付: 汇总各大能源实验室号的最新进展 + DOI 编号列表
```

### 大厂招聘

```
用户: 寻找"腾讯 2026 届暑期实习"的官方公告

执行逻辑:
1. search.py --keyword "腾讯 2026 暑期实习" --source recruitment
2. 过滤非官方号（中介、二手信息）
3. parse.py --mode recruitment 提取岗位清单
4. 去重 + 过滤超过30天的失效信息

交付: 岗位清单（职位/地点/薪资/截止日期/投递链接）
```

### 行业趋势调研

```
用户: "低空经济"在上海的政策补贴详情

执行逻辑:
1. search.py --keyword "低空经济 补贴" --region "上海" --source policy
2. 优先检索"上海发布"等官方号
3. parse.py 提取政策条文中的具体补贴金额
4. 交叉验证政策文号

交付: 政策摘要 + 补贴金额 + 原文链接
```

## 配置

编辑 `config/settings.yaml` 配置 API 密钥和参数。详见 `config/settings.example.yaml`。

## 文件结构

```
wechat-gongzhonghao-skill/
├── SKILL.md                          # 本文件
├── README.md                         # 项目说明（GitHub 展示）
├── requirements.txt                  # Python 依赖
├── config/
│   ├── settings.example.yaml         # 配置模板
│   ├── whitelist_academic.json       # 学术白名单
│   ├── whitelist_recruitment.json    # 招聘白名单
│   └── whitelist_official.json       # 官方机构白名单
├── scripts/
│   ├── search.py                     # 搜索模块
│   ├── parse.py                      # 内容解析模块
│   ├── verify.py                     # 验证与评分模块
│   ├── batch.py                      # 批量处理
│   └── utils/
│       ├── __init__.py
│       ├── cache_manager.py          # 缓存管理
│       ├── dedup.py                  # 去重逻辑
│       ├── ocr.py                    # OCR 增强
│       ├── proxy_pool.py            # 代理池管理
│       └── scoring.py               # 质量评分
├── references/
│   └── architecture.md               # 架构设计文档
└── cache/                            # 本地缓存目录
    └── .gitkeep
```

# Hong Kong Brand Alternatives — Trademark Translation Guideline

**Status:** Active general guideline (source sheet: [brand_alternatives.csv](brand_alternatives.csv), v4 final review).  
**Scope:** Applies across all Hong Kong city building facades, storefronts, neon signs, transit/vehicle liveries, commercial landmarks/malls, street furniture, and UI copy (alongside [tools/source/city/facades/hk_brands.json](../tools/source/city/facades/hk_brands.json) for generic original shop names).

## Core Rules

- **Never ship real commercial or transit trademarks.** Whenever a real Hong Kong brand, chain store, bank, restaurant, transit operator, vehicle make, or commercial mall/tower appears in visual references (Street View, photos, OSM tags), translate it to the vetted fictional alternative in this table.
- **Keep real public geographic street names.** Official-style Hong Kong corner street-name plates (`街名牌`) and public geographic district names remain real.
- **Respect the final-review exclusions.** Do not revert to previously rejected names or abbreviations noted in the review column (e.g., `MWB`, `HKTR`, `9-Twelve`, `Square`, `HDBC`, `Bonald's`, `KFD`, `ITH`, `GVP`, `Wavecrest`).
- **Use Traditional Chinese for in-game HK signage.** The source CSV uses Simplified Chinese for authoring convenience; when rasterizing Hong Kong storefronts, neon signs, or building titles in textures, render the corresponding Traditional Chinese glyphs (e.g., `貓巴`, `港軌`, `廿五時便利`, `惠滿`, `滿鮮食品`, `九喜珠寶`, `電堡電器`, `標達銀行`, `談仔四弟`, `鐘錶廣場`, `維港城`, `崇星百貨`, `維峰中心`, `西九雲塔`, `蔚瀾廣場`).
- **Generic local shops:** For non-chain local Hong Kong businesses (dried seafood, herbal medicine, pawn shops, cha chaan teng, tailors, money changers), continue using the original fictional names in [hk_brands.json](../tools/source/city/facades/hk_brands.json).
- **Keep the CSV and this guide in sync.** Update both [brand_alternatives.csv](brand_alternatives.csv) and this file if brand mappings change.

---

## 公共交通与车辆 (Public Transit & Vehicles)

| 原名称 | 推荐中文替代名 | 推荐英文/缩写 | 终审排查备注 |
|---|---|---|---|
| 九巴 (KMB) | 猫巴 | MeowBus | 移除MWB（撞车海外企业缩写），直接用完整词MeowBus |
| 城巴 (Citybus) | 埠巴 | BoroughBus | 复核安全 |
| 港铁 (MTR) | 港轨 | HKGR | 移除HKTR（撞车香港金管局运营的香港交易资料储存库） |
| 丰田 Coaster (小巴) | 卡波客车 | Kapozen 19 | 移除鸿驰/Hoko（汽车类重名及海外品牌）；原创词+19座小巴彩蛋 |
| 新渡轮 (Sun Ferry) | 月渡轮 | Moon Ferry | 复核安全 |

## 便利店与超市 (Convenience Stores & Supermarkets)

| 原名称 | 推荐中文替代名 | 推荐英文/缩写 | 终审排查备注 |
|---|---|---|---|
| 7-Eleven (七仔) | 廿五时便利 | Hour25 Mart | 移除9-Twelve，彻底避开“数字-数字”结构及政治组织重名 |
| OK便利店 (Circle K) | 角Q便利店 | Corner Q | 移除Square（撞车零售支付巨头Block/Square商标） |
| 惠康 (Wellcome) | 惠满 | Gladcome | 复核安全 |
| 百佳 (PARKnSHOP) | 千佳 | WALKnBAG | 将nSHOP改为nBAG，拉开与PARKnSHOP的后缀近似度 |
| 759阿信屋 | 760阿明屋 | 760 Ming Store | 复核安全 |
| 大昌食品 (DCH) | 满鲜食品 | ManSin Foods | 移除大盛食品（内地存在多家同类注册食品公司） |

## 药妆、零售与金铺 (Drugstores, Retail & Jewellery)

| 原名称 | 推荐中文替代名 | 推荐英文/缩写 | 终审排查备注 |
|---|---|---|---|
| 屈臣氏 (Watsons) | 威臣氏 | Wexsons | 按要求替换Mason，改用原创造词Wexsons，零保健品/药妆撞车 |
| 万宁 (Mannings) | 千宁 | Qiannings | 复核安全 |
| 莎莎 (Sasa) | 美娜美妆 | Meina Cosmetics | 复核安全 |
| 周大福 | 朱大禄 | Chu Tai Luk | 复核安全 |
| 周生生 | 邹兴兴 | Chau Hing Hing | 移除“生生”叠字，彻底拉开与驰名商标周生生的距离 |
| 六福珠宝 | 九喜珠宝 | KauHei Jewellery | 移除八福/Batfook，彻底避开-fook后缀 |
| 丰泽 (Fortress) | 电堡电器 | Voltress | 移除丰润（地名/同类重名）及与Fortress仅差一字的Portress |
| 百老汇 (Broadway) | 千老汇 | WideLane | 替换KiloWay，避免与电子类品牌Kiloview混淆 |

## 银行与金融 (Banks & Finance)

| 原名称 | 推荐中文替代名 | 推荐英文/缩写 | 终审排查备注 |
|---|---|---|---|
| 东亚银行 (BEA) | 西亚银行 | BWAH | 保留指定中文；移除BOWA（撞车德国医疗器械商标） |
| 汇丰银行 (HSBC) | 汇大银行 | WDBK | 移除HDBC（与HSBC仅差一字），改用粤拼缩写WDBK |
| 恒生银行 (Hang Seng) | 长升银行 | Cheung Sing Bank | 复核安全 |
| 中银香港 (BOC) | 维港银行 | VHBK | 复核安全 |
| 渣打银行 (Standard Chartered) | 标达银行 | Prime Ledger Bank | 移除Charter（撞车美国Charter通信及渣打核心词根） |

## 餐饮、快餐与茶餐厅 (Dining, Fast Food & Cha Chaan Teng)

| 原名称 | 推荐中文替代名 | 推荐英文/缩写 | 终审排查备注 |
|---|---|---|---|
| 大家乐 (Café de Coral) | 大家欢 | Café de Pearl | 复核安全 |
| 大快活 (Fairwood) | 大快意 | Gladwood | 复核安全 |
| 美心 (Maxim's) | 善心西饼 | Maysin Bakery | 去除-'s所有格结构，拉大与Maxim's的视觉与读音差异 |
| 翠华餐厅 | 翠韵餐厅 | Tsui Wan | 移除翠花（内地存在大量餐饮类注册商标） |
| 麦当劳 (McDonald's) | 笑叔汉堡 | GrinBurger | 移除Bonald's，彻底去除-onald's押韵后缀 |
| 肯德基 (KFC) | 金脆鸡 | Crunchy Roost | 移除肯德鸭/KFD，彻底避开“肯德”及K-F-X强维权组合 |
| 星巴克 (Starbucks) | 月光杯咖啡 | Moonmug | 复核安全 |
| 太平洋咖啡 (Pacific Coffee) | 海風咖啡 | Harbour Brew | 永樂街試作，暫用文字招牌，待美術確認 |
| 谭仔三哥 | 谈仔四弟 | TaanJai SeiDai | 复核安全 |

## 知名商场与商业大厦 (Malls & Commercial Landmarks)

| 原名称 | 推荐中文替代名 | 推荐英文/缩写 | 终审排查备注 |
|---|---|---|---|
| 时代广场 (Times Square) | 钟表广场 | Clocks Square | 复核安全 |
| 海港城 (Harbour City) | 维港城 | Cove City | 复核安全 |
| 朗豪坊 (Langham Place) | 朗月坊 | LungYuet Place | 复核安全 |
| 崇光百货 (SOGO) | 崇星百货 | ZOGU | 复核安全 |
| 国际金融中心 (IFC) | 维峰中心 | VicPeak Centre | 移除三字母高频撞车缩写ITH，改用独创商厦名 |
| 环球贸易广场 (ICC) | 西九云塔 | CloudSpire Plaza | 移除GVP（撞车医药行业标准缩写），改用独创地标名 |
| 太古广场 (Pacific Place) | 蔚澜广场 | AzureTide Place | 移除碧涛（撞车沙田碧涛花园）及Wavecrest（美国科技商标） |

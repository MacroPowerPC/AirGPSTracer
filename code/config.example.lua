-- Air780EGG GPS 记录器个人配置模板
-- 使用前请复制本文件为同目录下的 config.lua，并填入你的真实服务器地址与鉴权 Token。
-- 注意：config.lua 已被 .gitignore 忽略，切勿将真实凭据提交到版本库！

return {
    -- 数据上传与心跳接口（建议使用 HTTPS）
    upload_url = "https://your-domain.example.com/upload",
    status_url = "https://your-domain.example.com/status",

    -- 与服务器端环境变量 GPS_TOKEN 保持一致
    token = "CHANGE_ME_TOKEN",

    -- 可选：自定义 NTP 服务器（默认 ntp.aliyun.com）
    -- ntp_server = "ntp.aliyun.com",

    -- 可选：按需覆盖 main.lua 中的其他 CFG 参数
    -- freq = 60,
    -- min_move = 10,
    -- park_min = 15,
    -- park_net_min = 240,
}

---
name: image-scrub
description: 图片去元数据（白名单重建，只带像素，什么都不写回）。Use for every image before sending it to the user, and when asked to 图片去元数据、清 EXIF、strip image metadata。
---

# image-scrub

与 video-scrub 的 bare 档同一原则：**只带像素过去，元数据一个字节都不带，清理后什么都不写回。**

`{baseDir}` = 本文件所在目录。脚本 `{baseDir}/scripts/image-scrub.py`，只依赖 Pillow。

## 原理

解码像素 → 烘入 EXIF 方向（旋转先转正，再删方向标记）→ 内嵌 ICC 色彩配置先转 sRGB 再丢弃（避免删了配置颜色跑偏）→ 用纯像素新建图像保存。EXIF、GPS、XMP、IPTC、PNG 文本块、注释、ICC 全部没有通道进入输出。

格式处理：JPEG 尽量保持原量化表（quality keep，失败回退 95）；PNG 无损；WebP 无损（动图保留帧时长与循环）；GIF 动图保留帧与时长；BMP/TIFF 纯像素保存。透明通道保留；JPEG 无透明通道，带透明的图转 JPEG 时垫白底——正常情况下输出保持原格式，不做这种转换。

## 用法


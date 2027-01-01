<script setup lang="ts">
import gpl from '../../../LICENSE?raw'
import vue from '../../../licenses/Vue.txt?raw'
import lucide from '../../../licenses/Lucide.txt?raw'
import runtime from '../../../licenses/dotnet-runtime.txt?raw'
import rustSrec from '../../../licenses/rust-srec-MIT.txt?raw'
import rustSrecNotice from '../../../licenses/rust-srec-NOTICE.txt?raw'

const licenses = [
  ['GNU General Public License v3', gpl],
  ['rust-srec · MIT License', rustSrec],
  ['rust-srec · NOTICE', rustSrecNotice],
  ['Vue', vue],
  ['Lucide / Feather', lucide],
]
</script>

<template>
  <section class="panel stack">
    <h1>开源许可与版权声明</h1>
    <p>SRec © 2026 LiveStudy contributors。你可以按照 GPL 第 3 版修改和再分发本软件。本软件不提供任何担保。</p>
    <p>本项目使用独立运行的
      <a class="link" href="https://github.com/hua0512/rust-srec/tree/rust-srec-v0.9.4" target="_blank" rel="noreferrer">rust-srec v0.9.4</a>
      作为直播录制引擎，当前接入 B 站与抖音。rust-srec 按 MIT 或 Apache-2.0 双重许可发布，本项目选择 MIT 许可使用，保留其版权、许可与 NOTICE 声明。
    </p>
    <p>直播监控中的状态概览、平台与状态筛选、录制数据及异常诊断交互借鉴 rust-srec 控制台；界面以现有 Vue 3 技术栈实现，并保留 SRec 的录播学习、文稿、总结与笔记流程。</p>
    <details v-for="[title, text] in licenses" :key="title">
      <summary>{{ title }}</summary>
      <pre>{{ text }}</pre>
    </details>
    <details>
      <summary>旧版录制引擎的版权声明</summary>
      <p>早期版本曾内嵌
        <a class="link" href="https://github.com/BililiveRecorder/BililiveRecorder/tree/v2.20.0" target="_blank" rel="noreferrer">BililiveRecorder v2.20.0（录播姬）</a>，© 2018–2026 Genteure。项目于 2026-12-26 修改了构建、管理界面与直播状态查询。新安装使用 rust-srec，旧部署回退时仍可连接原有录播姬服务。
      </p>
      <h2>.NET Runtime</h2>
      <pre>{{ runtime }}</pre>
    </details>
    <a class="link" href="#/settings">返回设置</a>
  </section>
</template>

<style scoped>
summary { cursor: pointer; color: var(--accent) }
pre { white-space: pre-wrap; overflow-wrap: anywhere; font-size: 13px }
</style>

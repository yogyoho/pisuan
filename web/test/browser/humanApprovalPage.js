import { createApp, h } from 'vue'

import HumanApprovalModal from '@/components/HumanApprovalModal.vue'

// 手动页面验收夹具：通过 ?scenario=cards|slots|single 查看真实组件渲染与提交载荷。
const scenario = new URLSearchParams(window.location.search).get('scenario') || 'cards'

const cardQuestions = [
  {
    question_id: 'template',
    question: '「地表水环境影响预测」找到 3 份模板/样例，用哪份？',
    options: [
      {
        label: '模板库 · 五段式预测（推荐）',
        value: 'template-1',
        description:
          '来源：模板库｜插槽：3 项\n结构：污染源识别 → 预测情景 → 影响结果 → 保护措施\n预览：本工程施工期废水主要来自……\n\n详情：\n完整模板：本工程施工期废水主要来自（待填），经处理后回用，外排量为（待填）。\n插槽清单：施工废水量、处理回用率、外排去向\n适用：施工期水环境影响预测\n匹配：覆盖本节源强、预测和措施三段。'
      },
      {
        label: '模板库 · 源强分析型',
        value: 'template-2',
        description:
          '来源：模板库｜插槽：5 项\n结构：污染源识别 → 源强核算 → 影响预测\n预览：根据工程分析……\n\n详情：\n完整模板：根据工程分析，（待填）废水……\n插槽清单：废水量、COD、氨氮、SS、排放去向\n适用：源强论证\n匹配：侧重源强核算，影响预测较简。'
      },
      {
        label: '样例参照 · 现状调查型',
        value: 'sample-1',
        description:
          '来源：样例参照｜约 6 段\n结构：现状调查 → 影响分析 → 保护措施\n预览：某矿区地表水环境……\n\n详情：\n完整模板：某矿区地表水环境质量现状……\n插槽清单：不适用\n适用：现状调查型章节\n匹配：结构偏现状，预测部分较少。'
      },
      {
        label: '都不用，按常规写法',
        value: 'none',
        description: ''
      }
    ]
  }
]

const slotQuestions = [
  { question_id: 'scale', question: '生产规模，单位 Mt/a，例：8.0' },
  { question_id: 'years', question: '服务年限，单位 a，例：30' },
  { question_id: 'subsidence', question: '沉陷预测参数，填写概率积分法参数' },
  { question_id: 'restoration', question: '生态恢复指标，填写恢复目标' },
  { question_id: 'public', question: '公众参与调查数，单位份，例：120' }
]

const singleQuestion = [
  {
    question_id: 'confirm',
    question: '「地表水环境影响预测」成稿已在上面呈现，怎么处理？',
    options: [
      { label: '确认，写下一节（推荐）', value: 'confirm', description: '继续下一节' },
      { label: '要改', value: 'edit', description: '' },
      { label: '先停一下', value: 'stop', description: '' }
    ]
  }
]

const questionsByScenario = {
  cards: cardQuestions,
  slots: slotQuestions,
  single: singleQuestion
}

window.__submitted = null

createApp({
  render() {
    return h(HumanApprovalModal, {
      visible: true,
      questions: questionsByScenario[scenario],
      onSubmit: (answer) => {
        window.__submitted = answer
      }
    })
  }
}).mount('#app')

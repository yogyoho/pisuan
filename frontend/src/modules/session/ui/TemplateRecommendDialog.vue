<template>
  <Teleport to="body">
    <Transition name="template-recommend">
      <div v-if="visible" class="template-recommend-overlay">
        <section
          ref="modalElement"
          class="template-recommend-modal"
          :class="isSectionStage ? 'is-section' : 'is-template'"
          role="dialog"
          aria-modal="true"
          aria-labelledby="template-recommend-title"
          :aria-describedby="error ? errorId : undefined"
          tabindex="-1"
        >
          <header class="tr-head">
            <div class="tr-head-main">
              <span class="tr-kicker">
                <span class="tr-kicker-dot" aria-hidden="true"></span>
                逐节写作 · 第 {{ stepIndex }} 步 / 共 4 步
              </span>
              <h2 id="template-recommend-title">
                {{ isSectionStage ? '选择本轮写作的子节' : '选择本节段落模板' }}
              </h2>
              <p>
                {{
                  isSectionStage
                    ? '先按报告顺序推荐一节，也可以直接改选其它子节。'
                    : '比较候选模板的结构和插槽，选中后进入数据补全。'
                }}
              </p>
            </div>
            <div class="tr-head-actions">
              <span class="tr-head-pill">
                <Layers v-if="isSectionStage" :size="13" aria-hidden="true" />
                <FileText v-else :size="13" aria-hidden="true" />
                {{ isSectionStage ? railSectionNo : selectedSectionLabel || '段落模板' }}
              </span>
              <button
                type="button"
                class="tr-icon-btn"
                aria-label="关闭推荐弹窗"
                :disabled="isSubmitting"
                @click="handleClose"
              >
                <X :size="17" aria-hidden="true" />
              </button>
            </div>
          </header>

          <div class="tr-body">
            <aside class="tr-rail">
              <div class="tr-section-mark">
                <span class="tr-section-no">{{ railSectionNo }}</span>
                <span class="tr-tag is-warning">进行中</span>
              </div>
              <h3 class="tr-section-title">{{ railTitle }}</h3>
              <div class="tr-breadcrumb">
                <span>逐节写作</span>
                <i>/</i>
                <span>{{ isSectionStage ? '选择子节' : '选择模板' }}</span>
              </div>

              <div class="tr-report-card">
                <div class="tr-report-head">
                  <BookOpen :size="14" aria-hidden="true" />
                  <span>本轮写作</span>
                  <span class="tr-tag is-neutral">第 {{ stepIndex }} / 4 步</span>
                </div>
                <p class="tr-report-name">
                  {{
                    isSectionStage
                      ? '先从候选子节里确定本轮范围'
                      : selectedSectionLabel || '为本节选择段落模板'
                  }}
                </p>
                <div class="tr-step-track" aria-hidden="true">
                  <span
                    v-for="step in 4"
                    :key="step"
                    :class="{ 'is-done': step < stepIndex, 'is-active': step === stepIndex }"
                  ></span>
                </div>
                <div class="tr-progress-meta">
                  <span>本轮只写 1 节</span>
                  <span>{{ totalTemplateCount ? `${totalTemplateCount} 份候选模板` : '模板库候选' }}</span>
                </div>
              </div>

              <div class="tr-rail-head">
                写作流程
                <span>选中后继续下一步</span>
              </div>
              <ol class="tr-stepper">
                <li :class="{ 'is-done': stepIndex > 1, 'is-active': stepIndex === 1 }">
                  <span>1</span>
                  <div>
                    <b>选择子节</b>
                    <small>确定本轮写哪一节</small>
                  </div>
                </li>
                <li :class="{ 'is-done': stepIndex > 2, 'is-active': stepIndex === 2 }">
                  <span>2</span>
                  <div>
                    <b>选择模板</b>
                    <small>比较结构与插槽</small>
                  </div>
                </li>
                <li>
                  <span>3</span>
                  <div>
                    <b>补全数据</b>
                    <small>填写模板占位符</small>
                  </div>
                </li>
                <li>
                  <span>4</span>
                  <div>
                    <b>成稿确认</b>
                    <small>核对后写入本节</small>
                  </div>
                </li>
              </ol>

              <div class="tr-rail-note">
                <Info :size="13" aria-hidden="true" />
                <span>
                  {{
                    isSectionStage
                      ? '先给出一节推荐，也可以直接改选其它子节。'
                      : '模板只提供结构和占位符；选中后进入补全，不会直接写入正文。'
                  }}
                </span>
              </div>
            </aside>

            <main v-if="isSectionStage" class="tr-main tr-main-section">
              <div class="tr-intro">
                <div>
                  <h3>
                    本轮建议
                    <span class="tr-count">{{ sectionOptions.length }} 选 1</span>
                  </h3>
                  <p>{{ question?.question || '选择一个子节继续。' }}</p>
                </div>
                <span v-if="totalTemplateCount" class="tr-intro-aside">
                  {{ totalTemplateCount }} 份候选模板
                </span>
              </div>

              <div
                v-if="heroOption"
                class="tr-hero"
                :class="{
                  'is-selected': selectedValue === heroOption.value,
                  'is-expanded': isExpanded(heroOption.value)
                }"
                role="radio"
                :aria-checked="selectedValue === heroOption.value"
                tabindex="0"
                @click="selectOption(heroOption.value)"
                @keydown.enter.prevent="selectOption(heroOption.value)"
                @keydown.space.prevent="selectOption(heroOption.value)"
              >
                <input
                  class="tr-radio-input"
                  type="radio"
                  :name="radioName"
                  :value="heroOption.value"
                  :checked="selectedValue === heroOption.value"
                  tabindex="-1"
                  @change="selectOption(heroOption.value)"
                />
                <span class="tr-radio" aria-hidden="true"></span>
                <span class="tr-card-body">
                  <span class="tr-hero-top">
                    <span class="tr-sec-no">{{ heroOption.sectionNo || heroOption.label }}</span>
                    <span class="tr-badge-reco">
                      <Sparkles :size="11" aria-hidden="true" />
                      建议先写
                    </span>
                    <span class="tr-hero-order">第 1 个待写节</span>
                  </span>
                  <span class="tr-hero-title">
                    {{ heroOption.sectionTitle || heroOption.label }}
                  </span>
                  <span v-if="sectionMeta(heroOption)" class="tr-card-meta">
                    {{ sectionMeta(heroOption) }}
                  </span>
                  <span class="tr-why">
                    <Sparkles :size="12" aria-hidden="true" />
                    <span>按报告顺序推荐先写这一节，也可以直接改选其它子节。</span>
                  </span>
                  <span v-if="heroOption.quotes.length" class="tr-excerpts">
                    <span
                      v-for="(quote, index) in heroOption.quotes"
                      :key="`${heroOption.value}-quote-${index}`"
                      class="tr-excerpt"
                      :class="{ 'is-hidden': index > 0 && !isExpanded(heroOption.value) }"
                    >
                      {{ quote }}
                    </span>
                  </span>
                  <span
                    v-if="isExpanded(heroOption.value) && heroOption.notes.length"
                    class="tr-note-list"
                  >
                    <span v-for="(note, index) in heroOption.notes" :key="`${heroOption.value}-note-${index}`">
                      {{ note }}
                    </span>
                  </span>
                  <span class="tr-hero-foot">
                    <span v-if="heroOption.sampleCount">{{ heroOption.sampleCount }} 个样例节</span>
                    <span v-else>候选模板</span>
                    <button
                      v-if="hasDetails(heroOption)"
                      type="button"
                      class="tr-inline-action"
                      :aria-expanded="isExpanded(heroOption.value)"
                      @click.stop.prevent="toggleDetails(heroOption.value)"
                    >
                      {{ isExpanded(heroOption.value) ? '收起原文' : '展开原文' }}
                      <ChevronDown
                        :size="12"
                        :class="{ 'is-rotated': isExpanded(heroOption.value) }"
                        aria-hidden="true"
                      />
                    </button>
                  </span>
                </span>
              </div>

              <template v-if="altSectionOptions.length">
                <div class="tr-subhead">
                  其他子节
                  <span>可直接改选</span>
                </div>
                <div class="tr-list" role="radiogroup" :aria-label="'其他子节'">
                  <div
                    v-for="option in altSectionOptions"
                    :key="`${option.value}-${option.label}`"
                    class="tr-alt-card"
                    :class="{ 'is-selected': selectedValue === option.value }"
                    role="radio"
                    :aria-checked="selectedValue === option.value"
                    tabindex="0"
                    @click="selectOption(option.value)"
                    @keydown.enter.prevent="selectOption(option.value)"
                    @keydown.space.prevent="selectOption(option.value)"
                  >
                    <input
                      class="tr-radio-input"
                      type="radio"
                      :name="radioName"
                      :value="option.value"
                      :checked="selectedValue === option.value"
                      tabindex="-1"
                      @change="selectOption(option.value)"
                    />
                    <span class="tr-radio" aria-hidden="true"></span>
                    <span class="tr-card-body">
                      <span class="tr-alt-head">
                        <span class="tr-sec-no">{{ option.sectionNo || option.label }}</span>
                        <span class="tr-alt-title">
                          {{ option.sectionTitle || option.label }}
                        </span>
                      </span>
                      <span v-if="sectionMeta(option)" class="tr-card-meta">
                        {{ sectionMeta(option) }}
                      </span>
                      <span v-if="option.quotes.length" class="tr-excerpt is-compact">
                        {{ option.quotes[0] }}
                      </span>
                    </span>
                  </div>
                </div>
              </template>

              <button
                v-if="moreOption"
                ref="moreButton"
                type="button"
                class="tr-more"
                :disabled="isSubmitting"
                :aria-expanded="canExpandMore ? moreExpanded : undefined"
                @click="toggleMore"
              >
                <ListPlus :size="14" aria-hidden="true" />
                <span class="tr-more-label">{{ moreToggleLabel }}</span>
                <span v-if="moreHint && !moreExpanded" class="tr-more-hint">{{ moreHint }}</span>
                <ChevronDown
                  v-if="canExpandMore"
                  :size="14"
                  :class="{ 'is-rotated': moreExpanded }"
                  aria-hidden="true"
                />
                <ArrowRight v-else :size="14" aria-hidden="true" />
              </button>

              <div v-if="moreExpanded && canExpandMore" class="tr-more-list">
                <p class="tr-more-tip">选中一个子节会填入下方输入框，再继续下一步。</p>
                <button
                  v-for="section in moreSections"
                  :key="section.sectionNo"
                  type="button"
                  class="tr-more-item"
                  :class="{ 'is-selected': isMoreSectionSelected(section) }"
                  @click="chooseMoreSection(section)"
                >
                  <span class="tr-more-item-no">{{ section.sectionNo }}</span>
                  <span class="tr-more-item-title">
                    {{ section.sectionTitle || '未标注节名' }}
                  </span>
                  <span class="tr-more-item-action">
                    {{ isMoreSectionSelected(section) ? '已填入' : '填入' }}
                  </span>
                </button>
              </div>

              <div v-if="allowOther" class="tr-custom">
                <label class="tr-custom-label" for="template-recommend-custom">
                  都不合适？直接输入节名或关键字
                </label>
                <input
                  id="template-recommend-custom"
                  type="text"
                  :value="customText"
                  placeholder="例如 6.1.5 水源可供水量"
                  @input="handleCustomInput"
                />
              </div>
            </main>

            <div v-else class="tr-workbench">
              <main class="tr-main tr-main-template">
                <div class="tr-selected-section">
                  <span class="tr-sec-no">{{ sectionContext.no || '模板' }}</span>
                  <b>{{ sectionContext.title || '本节段落模板' }}</b>
                  <span v-if="templateOptions.length" class="tr-selected-count">
                    {{ templateOptions.length }} 份候选
                  </span>
                </div>
                <div class="tr-intro">
                  <div>
                    <h3>
                      可用模板
                      <span class="tr-count">{{ templateOptions.length }} 份</span>
                    </h3>
                    <p>{{ question?.question || '选择一份模板继续。' }}</p>
                  </div>
                </div>

                <div class="tr-list tr-template-list" role="radiogroup" aria-label="段落模板候选">
                  <div
                    v-for="option in templateOptions"
                    :key="`${option.value}-${option.label}`"
                    class="tr-tpl-card"
                    :class="{ 'is-selected': selectedValue === option.value }"
                    role="radio"
                    :aria-checked="selectedValue === option.value"
                    tabindex="0"
                    @click="selectOption(option.value)"
                    @keydown.enter.prevent="selectOption(option.value)"
                    @keydown.space.prevent="selectOption(option.value)"
                  >
                    <input
                      class="tr-radio-input"
                      type="radio"
                      :name="radioName"
                      :value="option.value"
                      :checked="selectedValue === option.value"
                      tabindex="-1"
                      @change="selectOption(option.value)"
                    />
                    <span class="tr-radio" aria-hidden="true"></span>
                    <span class="tr-card-body">
                      <span class="tr-tpl-head">
                        <span class="tr-tpl-kind">{{ option.kindLabel }}</span>
                        <span class="tr-tpl-title">{{ option.label }}</span>
                        <span v-if="option.recommended" class="tr-badge-reco is-small">推荐</span>
                      </span>
                      <span v-if="templateMeta(option)" class="tr-card-meta">
                        {{ templateMeta(option) }}
                      </span>
                      <span v-if="option.preview" class="tr-excerpt is-compact">
                        {{ option.preview }}
                      </span>
                      <span class="tr-tpl-foot">
                        <Info :size="11" aria-hidden="true" />
                        {{
                          option.slotCount
                            ? `选中后需补全 ${option.slotCount} 项数据`
                            : option.slotCount === 0
                              ? '无需补全，直接进入下一步'
                              : '选中后查看可填数据'
                        }}
                      </span>
                    </span>
                  </div>
                </div>

                <div
                  v-if="fallbackOption"
                  class="tr-none-card"
                  :class="{ 'is-selected': selectedValue === fallbackOption.value }"
                  role="radio"
                  :aria-checked="selectedValue === fallbackOption.value"
                  tabindex="0"
                  @click="selectOption(fallbackOption.value)"
                  @keydown.enter.prevent="selectOption(fallbackOption.value)"
                  @keydown.space.prevent="selectOption(fallbackOption.value)"
                >
                  <input
                    class="tr-radio-input"
                    type="radio"
                    :name="radioName"
                    :value="fallbackOption.value"
                    :checked="selectedValue === fallbackOption.value"
                    tabindex="-1"
                    @change="selectOption(fallbackOption.value)"
                  />
                  <span class="tr-radio" aria-hidden="true"></span>
                  <span class="tr-none-body">
                    <span class="tr-none-title">{{ fallbackOption.label }}</span>
                    <span class="tr-none-desc">
                      {{ fallbackOption.description || '不套用固定模板，按常规写法继续。' }}
                    </span>
                  </span>
                </div>

                <div v-if="allowOther" class="tr-custom">
                  <label class="tr-custom-label" for="template-recommend-custom">
                    都不合适？直接说明你的写法
                  </label>
                  <input
                    id="template-recommend-custom"
                    type="text"
                    :value="customText"
                    placeholder="例如按常规叙述写，不套用模板"
                    @input="handleCustomInput"
                  />
                </div>
              </main>

              <aside class="tr-preview" aria-live="polite">
                <template v-if="selectedOption">
                  <div class="tr-preview-kicker">模板预览</div>
                  <div class="tr-preview-head">
                    <span class="tr-tpl-kind">
                      {{ selectedOptionIsFallback ? '不使用模板' : selectedOption.kindLabel }}
                    </span>
                    <span v-if="!selectedOptionIsFallback" class="tr-tag is-success">
                      {{ selectedOption.source || '模板库' }}
                    </span>
                  </div>
                  <h3>{{ selectedOption.label }}</h3>
                  <p v-if="!selectedOptionIsFallback && previewMeta" class="tr-preview-meta">
                    {{ previewMeta }}
                  </p>

                  <div class="tr-callout">
                    <div class="tr-callout-title">
                      <Sparkles :size="12" aria-hidden="true" />
                      <span>{{ selectedOptionIsFallback ? '继续方式' : selectedOption.recommended ? '推荐理由' : '适用场景' }}</span>
                    </div>
                    <p>
                      {{
                        selectedOptionIsFallback
                          ? selectedOption.description || '不套用固定模板，按常规写法继续。'
                          : selectedOption.reason ||
                            selectedOption.summary ||
                            '选中后按模板结构补全本节数据。'
                      }}
                    </p>
                  </div>

                  <template v-if="!selectedOptionIsFallback">
                    <div v-if="selectedOption.stages.length" class="tr-preview-block">
                      <h4>结构骨架</h4>
                      <div class="tr-stage-strip">
                        <template
                          v-for="(stage, index) in selectedOption.stages"
                          :key="`${selectedOption.value}-stage-${index}`"
                        >
                          <span class="tr-stage-chip">{{ stage }}</span>
                          <ArrowRight
                            v-if="index < selectedOption.stages.length - 1"
                            :size="11"
                            class="tr-stage-arrow"
                            aria-hidden="true"
                          />
                        </template>
                      </div>
                    </div>

                    <div v-if="templateSegments.length" class="tr-preview-block">
                      <h4>完整模板</h4>
                      <div class="tr-template-full">
                        <template
                          v-for="(segment, index) in templateSegments"
                          :key="`${selectedOption.value}-segment-${index}`"
                        >
                          <span v-if="segment.slot" class="tr-slot">{{ segment.text }}</span>
                          <template v-else>{{ segment.text }}</template>
                        </template>
                      </div>
                    </div>
                    <div v-else-if="selectedOption.preview" class="tr-preview-block">
                      <h4>模板预览</h4>
                      <div class="tr-template-full">{{ selectedOption.preview }}</div>
                      <p class="tr-table-hint">当前卡片未携带完整正文，选定后进入下一步补全。</p>
                    </div>

                    <div class="tr-preview-block">
                      <h4>
                        可填数据
                        <span>{{ slotSummary }}</span>
                      </h4>
                      <div v-if="selectedOption.slots.length" class="tr-chip-row">
                        <span
                          v-for="slot in selectedOption.slots"
                          :key="`${selectedOption.value}-slot-${slot}`"
                          class="tr-chip"
                        >
                          {{ slot }}
                        </span>
                      </div>
                      <div v-else-if="selectedOption.slotCount" class="tr-chip-row">
                        <span class="tr-chip is-more">
                          {{ selectedOption.slotCount }} 项，名称在下一步展示
                        </span>
                      </div>
                      <div v-else class="tr-chip-row">
                        <span class="tr-chip is-more">无需补全</span>
                      </div>
                    </div>

                    <div class="tr-preview-source">
                      <BookOpen :size="12" aria-hidden="true" />
                      <span>来源：{{ selectedOption.source || '模板库' }}</span>
                      <template v-if="selectedOption.section">
                        <i>·</i>
                        <span>{{ selectedOption.section }}</span>
                      </template>
                    </div>
                  </template>
                </template>
                <div v-else class="tr-preview-empty">选择一个候选查看模板内容。</div>
              </aside>
            </div>
          </div>

          <footer class="tr-foot">
            <div class="tr-foot-summary">
              <Check :size="14" aria-hidden="true" />
              <span v-if="selectedOption">
                已选
                <b>
                  {{
                    selectedOptionIsFallback
                      ? selectedOption.label
                      : selectedOption.sectionNo
                        ? `${selectedOption.sectionNo} ${selectedOption.sectionTitle || ''}`.trim()
                        : selectedOption.label
                  }}
                </b>
                <template v-if="!selectedOptionIsFallback && selectedOption.templateCount">
                  · {{ selectedOption.templateCount }} 份模板可用
                </template>
                <template
                  v-else-if="!selectedOptionIsFallback && selectedOption.slotCount !== null"
                >
                  · {{ slotSummary }}
                </template>
              </span>
              <span v-else-if="customText.trim()">已输入自定义说明</span>
              <span v-else>请选择一个候选</span>
              <span class="tr-foot-hint">{{ footerHint }}</span>
              <!-- 提交失败等来自对话页的原因（上游任务模型的契约），同一张卡可直接重试 -->
              <span v-if="error" :id="errorId" class="tr-foot-error" role="alert">{{ error }}</span>
            </div>
            <div class="tr-foot-actions">
              <button
                type="button"
                class="tr-btn is-ghost"
                :disabled="isSubmitting"
                @click="handleStop"
              >
                {{ stopLabel }}
              </button>
              <button
                type="button"
                class="tr-btn is-primary"
                :disabled="!canSubmit || isSubmitting || submitDisabled"
                @click="handlePrimary"
              >
                <span>{{ primaryLabel }}</span>
                <ArrowRight :size="14" aria-hidden="true" />
              </button>
            </div>
          </footer>
        </section>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, useId, watch } from 'vue'
import {
  ArrowRight,
  BookOpen,
  Check,
  ChevronDown,
  FileText,
  Info,
  Layers,
  ListPlus,
  Sparkles,
  X
} from '@lucide/vue'

import { buildQuestionAnswer } from '@/modules/session/model/questionUtils'
import { parseMoreSections, parseRecommendation } from '@/modules/session/model/recommendationUtils'

const props = defineProps({
  visible: {
    type: Boolean,
    default: false
  },
  questions: {
    type: Array,
    default: () => []
  },
  stage: {
    type: String,
    default: ''
  },
  dialogKey: {
    type: String,
    default: ''
  },
  // [pisuan-custom] 接入上游任务模型所需的两个契约，与上游的 HumanApprovalModal 一致：
  // error 是提交失败等原因（等待点保留时显示在卡里）；submitDisabled 表示任务已无法继续
  // （如对话的工作目录不可用），此时所有提交入口关闭，只能取消。
  error: {
    type: String,
    default: ''
  },
  submitDisabled: {
    type: Boolean,
    default: false
  }
})

const errorId = `template-recommend-error-${useId()}`

const emit = defineEmits(['submit', 'cancel'])

const modalElement = ref(null)
const moreButton = ref(null)
const selectedValue = ref('')
const customText = ref('')
const expandedValues = ref([])
const moreExpanded = ref(false)
const isSubmitting = ref(false)
let activeDialogKey = ''
let lastFocusedElement = null
let previousBodyOverflow = ''
let shellOpen = false

const recommendation = computed(() => parseRecommendation(props.questions))
const isSectionStage = computed(
  () => (recommendation.value?.stage || props.stage || 'section') === 'section'
)
const question = computed(() => recommendation.value?.question || props.questions[0] || null)
const sectionOptions = computed(() => recommendation.value?.sectionOptions || [])
const templateOptions = computed(() => recommendation.value?.templateOptions || [])
const fallbackOption = computed(() => recommendation.value?.fallbackOption || null)
const moreOption = computed(() => recommendation.value?.moreOption || null)
const stopOption = computed(() => recommendation.value?.stopOption || null)
const heroOption = computed(() => sectionOptions.value[0] || null)
const altSectionOptions = computed(() => sectionOptions.value.slice(1))
const stepIndex = computed(() => (isSectionStage.value ? 1 : 2))
const questionId = computed(
  () => question.value?.questionId || question.value?.question_id || ''
)
const allowOther = computed(() =>
  Boolean(question.value?.allowOther ?? question.value?.allow_other)
)
const radioName = computed(() => `template-recommend-${questionId.value || 'option'}`)

const selectedOption = computed(() => {
  if (!selectedValue.value) return null
  return recommendation.value?.options.find((option) => option.value === selectedValue.value) || null
})
const selectedOptionIsFallback = computed(
  () => Boolean(fallbackOption.value && selectedValue.value === fallbackOption.value.value)
)

const sectionContext = computed(() => {
  const text = String(question.value?.question || '')
  const match = text.match(
    /^(\d+(?:\.\d+)*)\s+(.+?)(?:找到|有|共|用哪份|的模板|，|。|$)/
  )
  return {
    no: match?.[1]?.trim() || '',
    title: match?.[2]?.replace(/[，,。；;：:\s]+$/, '').trim() || ''
  }
})

const parentSectionNo = computed(() => {
  const text = String(question.value?.question || '')
  const match = text.match(/^\s*(\d+(?:\.\d+)*)/)
  return match?.[1] || ''
})

const railSectionNo = computed(() => {
  if (isSectionStage.value) return parentSectionNo.value || '写作'
  return sectionContext.value.no || '模板'
})
const railTitle = computed(() =>
  isSectionStage.value ? '本轮子节推荐' : sectionContext.value.title || '段落模板'
)
const selectedSectionLabel = computed(() => {
  const no = sectionContext.value.no
  const title = sectionContext.value.title
  return [no, title].filter(Boolean).join(' ')
})

const totalTemplateCount = computed(() => {
  if (!isSectionStage.value) return templateOptions.value.length
  const total = sectionOptions.value.reduce(
    (sum, option) => sum + (Number(option.templateCount) || 0),
    0
  )
  return total || null
})

const moreLabel = computed(() => {
  const label = moreOption.value?.label || '查看其余子节'
  return label.replace(/^看其余/, '查看其余')
})
const moreHint = computed(() =>
  String(moreOption.value?.description || '').split('\n')[0].trim()
)
const moreSections = computed(() => parseMoreSections(moreOption.value?.description))
const canExpandMore = computed(
  () => allowOther.value && moreSections.value.length > 0
)
const moreToggleLabel = computed(() => {
  if (!moreExpanded.value) return moreLabel.value
  if (moreLabel.value.startsWith('查看其余')) {
    return moreLabel.value.replace(/^查看其余/, '收起其余')
  }
  return '收起其余子节'
})
const stopLabel = computed(() => stopOption.value?.label || '先停一下')

const canSubmit = computed(() => Boolean(selectedValue.value || customText.value.trim()))

const primaryLabel = computed(() => {
  if (customText.value.trim()) return '继续下一步'
  if (isSectionStage.value) {
    const count = selectedOption.value?.templateCount
    return count ? `查看 ${count} 份模板` : '继续下一步'
  }
  if (selectedOptionIsFallback.value) {
    const label = fallbackOption.value?.label || ''
    if (/常规/.test(label)) return '按常规写法继续'
    if (/换一组/.test(label)) return '换一组'
    return '继续下一步'
  }
  const slotCount = selectedOption.value?.slotCount
  if (slotCount > 0) return `用这份模板，补全 ${slotCount} 项`
  if (slotCount === 0) return '使用这份模板'
  return '使用这份模板'
})

const footerHint = computed(() => {
  if (customText.value.trim()) return '将按你的说明继续'
  if (isSectionStage.value) return '进入下一步再决定用哪份'
  if (selectedOptionIsFallback.value) {
    return /换一组/.test(fallbackOption.value?.label || '') ? '回到子节清单重选' : '不使用固定模板'
  }
  if (selectedOption.value?.slotCount) return '下一步补全模板插槽'
  return '下一步直接确认'
})

const previewMeta = computed(() => {
  if (!selectedOption.value || selectedOptionIsFallback.value) return ''
  const parts = []
  if (selectedOption.value.source) parts.push(selectedOption.value.source)
  if (selectedOption.value.kindLabel) parts.push(selectedOption.value.kindLabel)
  parts.push(slotSummary.value)
  return parts.join(' · ')
})

const slotSummary = computed(() => {
  const option = selectedOption.value
  if (!option) return '未标注'
  if (option.slotCount === 0) return '无需补全'
  if (option.slotCount) return `${option.slotCount} 项`
  if (option.slots?.length) return `${option.slots.length} 项`
  return '未标注'
})

const templateSegments = computed(() => {
  const text = String(selectedOption.value?.fullTemplate || '')
  if (!text) return []
  return text
    .split(/(\{\{[^}]+\}\})/g)
    .filter(Boolean)
    .map((segment) => {
      const slot = /^\{\{[^}]+\}\}$/.test(segment)
      return {
        slot,
        text: slot ? segment.slice(2, -2) : segment
      }
    })
})

const sectionMeta = (option) => {
  if (!option) return ''
  const parts = []
  if (option.templateCount) parts.push(`${option.templateCount} 份模板`)
  if (option.sampleCount) parts.push(`${option.sampleCount} 个样例节`)
  return parts.join(' · ')
}

const templateMeta = (option) => {
  if (!option) return ''
  const parts = []
  if (option.source) parts.push(option.source)
  if (option.slotCount === 0) parts.push('0 项插槽')
  else if (option.slotCount) parts.push(`${option.slotCount} 项插槽`)
  else if (option.slots?.length) parts.push(`${option.slots.length} 项插槽`)
  if (option.kindLabel) parts.push(option.kindLabel)
  return parts.join(' · ')
}

const hasDetails = (option) =>
  Boolean(option && (option.quotes.length > 1 || option.notes.length))

const isExpanded = (value) => expandedValues.value.includes(value)

const toggleDetails = (value) => {
  expandedValues.value = isExpanded(value)
    ? expandedValues.value.filter((item) => item !== value)
    : [...expandedValues.value, value]
}

const selectOption = (value) => {
  selectedValue.value = value
  customText.value = ''
}

const handleCustomInput = (event) => {
  customText.value = event.target.value
  if (customText.value.trim()) selectedValue.value = ''
}

// 所有提交入口（主按钮、卡里的停止项、「查看其余」）都经过这里
const submitAnswer = (answer) => {
  if (!questionId.value || isSubmitting.value || props.submitDisabled) return
  isSubmitting.value = true
  emit('submit', { [questionId.value]: answer })
}

const handlePrimary = () => {
  const custom = customText.value.trim()
  const answer = buildQuestionAnswer(
    {
      ...question.value,
      questionId: questionId.value,
      allowOther: allowOther.value
    },
    selectedValue.value ? [selectedValue.value] : [],
    customText.value,
    Boolean(custom)
  )
  if (answer === undefined || answer === null || answer === '') return
  submitAnswer(answer)
}

const submitMore = () => {
  if (moreOption.value) submitAnswer(moreOption.value.value)
}

const moreSectionLabel = (section) =>
  [section.sectionNo, section.sectionTitle].filter(Boolean).join(' ')

const isMoreSectionSelected = (section) =>
  customText.value.trim() === moreSectionLabel(section)

const chooseMoreSection = (section) => {
  customText.value = moreSectionLabel(section)
  selectedValue.value = ''
  moreExpanded.value = false
  nextTick(() => moreButton.value?.focus())
}

const toggleMore = () => {
  if (!canExpandMore.value) {
    submitMore()
    return
  }
  moreExpanded.value = !moreExpanded.value
}

const handleStop = () => {
  // 任务已无法继续时，「先停一下」只是停止，不再作为答案续跑
  if (stopOption.value && !props.submitDisabled) {
    submitAnswer(stopOption.value.value)
    return
  }
  if (!isSubmitting.value) emit('cancel')
}

const handleClose = () => {
  if (!isSubmitting.value) emit('cancel')
}

const lockBody = () => {
  if (typeof document === 'undefined') return
  previousBodyOverflow = document.body.style.overflow
  document.body.style.overflow = 'hidden'
}

const unlockBody = () => {
  if (typeof document === 'undefined') return
  document.body.style.overflow = previousBodyOverflow
}

const focusModal = () => {
  nextTick(() => modalElement.value?.focus())
}

const handleKeydown = (event) => {
  if (event.key !== 'Escape') return
  event.preventDefault()
  handleClose()
}

const openShell = () => {
  if (shellOpen) return
  shellOpen = true
  lastFocusedElement = typeof document !== 'undefined' ? document.activeElement : null
  lockBody()
  if (typeof document !== 'undefined') {
    document.addEventListener('keydown', handleKeydown)
  }
  focusModal()
}

const closeShell = () => {
  if (!shellOpen) return
  shellOpen = false
  unlockBody()
  if (typeof document !== 'undefined') {
    document.removeEventListener('keydown', handleKeydown)
  }
  lastFocusedElement?.focus?.()
  lastFocusedElement = null
}

const resetSelection = () => {
  customText.value = ''
  expandedValues.value = []
  moreExpanded.value = false
  isSubmitting.value = false
  const first = isSectionStage.value ? sectionOptions.value[0] : templateOptions.value[0]
  selectedValue.value = first?.value || fallbackOption.value?.value || ''
}

watch(
  () => [props.visible, props.dialogKey, props.stage, props.questions],
  ([visible]) => {
    if (visible) {
      const nextKey = `${props.dialogKey}|${props.stage}`
      if (activeDialogKey !== nextKey) {
        activeDialogKey = nextKey
        resetSelection()
      }
      openShell()
      return
    }
    activeDialogKey = ''
    closeShell()
  },
  { immediate: true }
)

// 对话页回传了原因（如提交失败）而等待点仍在：解除提交中状态，同一张卡可以直接重试。
watch(
  () => props.error,
  (error) => {
    if (error) isSubmitting.value = false
  }
)

onBeforeUnmount(() => {
  closeShell()
})
</script>

<style scoped lang="less">
.template-recommend-overlay {
  position: fixed;
  inset: 0;
  z-index: 1250;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background: rgba(17, 24, 39, 0.38);
  backdrop-filter: blur(7px);
}

.template-recommend-modal {
  --rail: 292px;
  display: flex;
  flex-direction: column;
  width: min(1000px, 100%);
  height: min(800px, calc(100vh - 48px));
  height: min(800px, calc(100dvh - 48px));
  overflow: hidden;
  border: 1px solid var(--gray-200);
  border-radius: 18px;
  background: var(--gray-0);
  box-shadow: 0 28px 90px rgba(15, 23, 42, 0.24);
  color: var(--color-text);
  font-size: 13px;
  line-height: 1.5;
  outline: none;

  &.is-template {
    --rail: 300px;
    width: min(1180px, 100%);
  }

  button,
  input {
    font: inherit;
  }

  button {
    cursor: pointer;
  }

  svg {
    display: block;
    flex: 0 0 auto;
  }
}

.tr-head {
  display: flex;
  flex: 0 0 auto;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
  padding: 16px 22px;
  border-bottom: 1px solid var(--gray-100);
  background: var(--gray-0);
}

.tr-head-main {
  min-width: 0;

  h2 {
    margin: 4px 0 0;
    color: var(--color-text);
    font-size: var(--type-section-size);
    font-weight: var(--type-weight-semibold);
    line-height: 1.28;
    letter-spacing: -0.015em;
  }

  p {
    margin: 4px 0 0;
    color: var(--color-text-tertiary);
    font-size: var(--type-meta-size);
  }
}

.tr-kicker {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
  font-weight: var(--type-weight-medium);
  letter-spacing: 0.04em;
  text-transform: uppercase;
}

.tr-kicker-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--main-color);
}

.tr-head-actions {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 8px;
}

.tr-head-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 30px;
  max-width: 220px;
  padding: 0 10px;
  overflow: hidden;
  border: 1px solid var(--gray-200);
  border-radius: 8px;
  background: var(--gray-25);
  color: var(--color-text-secondary);
  font-size: 11px;
  font-weight: 500;
  text-overflow: ellipsis;
  white-space: nowrap;

  svg {
    color: var(--main-color);
  }
}

.tr-icon-btn {
  display: grid;
  width: 30px;
  height: 30px;
  place-items: center;
  border: 1px solid var(--gray-200);
  border-radius: 8px;
  background: var(--gray-0);
  color: var(--color-text-tertiary);
  transition:
    background-color 0.16s ease,
    color 0.16s ease,
    border-color 0.16s ease;

  &:hover {
    border-color: var(--main-200);
    background: var(--main-40);
    color: var(--main-color);
  }

  &:disabled {
    cursor: default;
    opacity: 0.5;
  }
}

.tr-body {
  display: grid;
  flex: 1;
  min-height: 0;
  grid-template-columns: var(--rail) minmax(0, 1fr);
  background: var(--gray-0);
}

.tr-rail {
  display: flex;
  min-height: 0;
  flex-direction: column;
  gap: 13px;
  padding: 17px 15px;
  overflow-y: auto;
  border-right: 1px solid var(--gray-100);
  background: var(--gray-25);
}

.tr-section-mark {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.tr-section-no {
  color: var(--main-color);
  font-size: var(--type-page-size);
  font-weight: var(--type-weight-semibold);
  line-height: 1;
  letter-spacing: -0.04em;
}

.tr-tag {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 20px;
  padding: 0 6px;
  border-radius: 5px;
  font-size: var(--type-caption-size);
  font-weight: 600;
  white-space: nowrap;

  &.is-warning {
    border: 1px solid var(--second-200);
    background: var(--second-40);
    color: var(--second-700);
  }

  &.is-neutral {
    border: 1px solid var(--gray-200);
    background: var(--gray-50);
    color: var(--color-text-tertiary);
  }

  &.is-success {
    border: 1px solid var(--color-success-500);
    background: var(--color-success-50);
    color: var(--color-success-700);
  }
}

.tr-section-title {
  margin: -5px 0 0;
  color: var(--color-text);
  font-size: 14px;
  font-weight: 600;
  line-height: 1.4;
}

.tr-breadcrumb {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px;
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);

  i {
    color: var(--gray-300);
    font-style: normal;
  }
}

.tr-report-card {
  padding: 10px;
  border: 1px solid var(--gray-200);
  border-radius: 10px;
  background: var(--gray-0);
}

.tr-report-head {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--color-text-secondary);
  font-size: var(--type-caption-size);
  font-weight: 600;

  svg {
    color: var(--main-color);
  }

  .tr-tag {
    margin-left: auto;
  }
}

.tr-report-name {
  margin: 7px 0 9px;
  color: var(--color-text);
  font-size: 12px;
  font-weight: 500;
  line-height: 1.45;
}

.tr-step-track {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 4px;

  span {
    height: 4px;
    border-radius: 99px;
    background: var(--gray-100);

    &.is-done {
      background: var(--main-300);
    }

    &.is-active {
      background: var(--main-color);
    }
  }
}

.tr-progress-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: 7px;
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
}

.tr-rail-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  padding-top: 3px;
  color: var(--color-text-secondary);
  font-size: var(--type-caption-size);
  font-weight: 600;

  span {
    color: var(--color-text-tertiary);
    font-size: var(--type-caption-size);
    font-weight: 400;
  }
}

.tr-stepper {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin: 0;
  padding: 0;
  list-style: none;

  li {
    display: grid;
    grid-template-columns: 20px minmax(0, 1fr);
    align-items: start;
    gap: 8px;
    padding: 5px 0;
    color: var(--color-text-tertiary);

    > span {
      display: grid;
      width: 18px;
      height: 18px;
      place-items: center;
      border: 1px solid var(--gray-200);
      border-radius: 50%;
      background: var(--gray-0);
      font-size: var(--type-caption-size);
      font-weight: 600;
    }

    b {
      display: block;
      color: var(--color-text-secondary);
      font-size: var(--type-caption-size);
      font-weight: 600;
      line-height: 1.5;
    }

    small {
      display: block;
      color: var(--color-text-tertiary);
      font-size: var(--type-caption-size);
      line-height: 1.5;
    }

    &.is-active > span {
      border-color: var(--main-color);
      background: var(--main-color);
      color: var(--gray-0);
    }

    &.is-done > span {
      border-color: var(--main-200);
      background: var(--main-40);
      color: var(--main-color);
    }

    &.is-active b {
      color: var(--color-text);
    }
  }
}

.tr-rail-note {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin-top: auto;
  padding: 9px 10px;
  border: 1px dashed var(--gray-200);
  border-radius: 8px;
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
  line-height: 1.55;

  svg {
    margin-top: 1px;
    color: var(--main-color);
  }
}

.tr-main {
  min-width: 0;
  overflow-y: auto;
  scrollbar-gutter: stable;
}

.tr-main-section {
  padding: 18px 22px 22px;
}

.tr-intro {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  margin-bottom: 12px;

  h3 {
    display: flex;
    align-items: center;
    gap: 7px;
    margin: 0;
    color: var(--color-text);
    font-size: 13px;
    font-weight: 600;
  }

  p {
    margin: 4px 0 0;
    color: var(--color-text-tertiary);
    font-size: 11px;
    line-height: 1.55;
  }
}

.tr-count {
  display: inline-flex;
  height: 19px;
  align-items: center;
  padding: 0 6px;
  border-radius: 5px;
  background: var(--main-40);
  color: var(--main-700);
  font-size: var(--type-caption-size);
  font-weight: 600;
}

.tr-intro-aside {
  flex: 0 0 auto;
  padding-top: 2px;
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
  white-space: nowrap;
}

.tr-hero {
  position: relative;
  display: grid;
  grid-template-columns: 17px minmax(0, 1fr);
  gap: 10px;
  padding: 14px;
  border: 1px solid var(--main-200);
  border-radius: 13px;
  background:
    linear-gradient(135deg, rgba(var(--main-color-rgb), 0.08), transparent 58%),
    var(--gray-0);
  cursor: pointer;
  transition:
    border-color 0.16s ease,
    box-shadow 0.16s ease,
    background-color 0.16s ease;

  &:hover {
    border-color: var(--main-color);
  }

  &:focus-visible {
    outline: 2px solid var(--main-300);
    outline-offset: 2px;
  }

  &.is-selected {
    border-color: var(--main-color);
    box-shadow: 0 0 0 2px var(--main-50);
  }
}

.tr-radio-input {
  position: absolute;
  width: 1px;
  height: 1px;
  opacity: 0;
  pointer-events: none;
}

.tr-radio {
  position: relative;
  display: block;
  width: 15px;
  height: 15px;
  margin-top: 2px;
  border: 1.5px solid var(--gray-300);
  border-radius: 50%;
  background: var(--gray-0);
  transition:
    border-color 0.16s ease,
    box-shadow 0.16s ease;

  &::after {
    position: absolute;
    inset: 2.5px;
    border-radius: 50%;
    background: var(--main-color);
    content: '';
    opacity: 0;
    transform: scale(0.5);
    transition:
      transform 0.16s ease,
      opacity 0.16s ease;
  }
}

.is-selected > .tr-radio {
  border-color: var(--main-color);

  &::after {
    opacity: 1;
    transform: scale(1);
  }
}

.tr-card-body {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 6px;
}

.tr-hero-top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.tr-badge-reco {
  display: inline-flex;
  height: 20px;
  align-items: center;
  gap: 4px;
  padding: 0 7px;
  border: 1px solid var(--main-200);
  border-radius: 5px;
  background: var(--main-40);
  color: var(--main-700);
  font-size: var(--type-caption-size);
  font-weight: 600;

  &.is-small {
    height: 18px;
    font-size: var(--type-caption-size);
  }
}

.tr-hero-order {
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
}

.tr-hero-title {
  color: var(--color-text);
  font-size: 16px;
  font-weight: 600;
  line-height: 1.35;
  letter-spacing: -0.01em;
}

.tr-card-meta {
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
  line-height: 1.4;
}

.tr-why {
  display: flex;
  align-items: flex-start;
  gap: 5px;
  color: var(--color-text-secondary);
  font-size: var(--type-caption-size);
  line-height: 1.5;

  svg {
    margin-top: 1px;
    color: var(--main-color);
  }
}

.tr-excerpts {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-top: 1px;
  padding-left: 9px;
  border-left: 2px solid var(--main-100);
}

.tr-excerpt {
  display: -webkit-box;
  overflow: hidden;
  color: var(--color-text-secondary);
  font-size: var(--type-caption-size);
  line-height: 1.55;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;

  &.is-compact {
    -webkit-line-clamp: 2;
  }

  &.is-hidden {
    display: none;
  }
}

.tr-note-list {
  display: flex;
  flex-direction: column;
  gap: 3px;
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
  line-height: 1.5;
}

.tr-hero-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-top: 8px;
  border-top: 1px solid var(--gray-100);
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
}

.tr-inline-action {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 0;
  border: 0;
  background: transparent;
  color: var(--main-color);
  font-size: var(--type-caption-size);
  font-weight: 500;

  svg {
    transition: transform 0.16s ease;

    &.is-rotated {
      transform: rotate(180deg);
    }
  }
}

.tr-subhead {
  display: flex;
  align-items: baseline;
  gap: 7px;
  margin: 17px 1px 7px;
  color: var(--color-text-secondary);
  font-size: var(--type-caption-size);
  font-weight: 600;

  span {
    color: var(--color-text-tertiary);
    font-size: var(--type-caption-size);
    font-weight: 400;
  }
}

.tr-list {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.tr-alt-card {
  position: relative;
  display: grid;
  grid-template-columns: 17px minmax(0, 1fr);
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid var(--gray-200);
  border-radius: 10px;
  background: var(--gray-0);
  cursor: pointer;
  transition:
    border-color 0.16s ease,
    background-color 0.16s ease,
    box-shadow 0.16s ease;

  &:hover {
    border-color: var(--main-200);
    background: var(--gray-25);
  }

  &:focus-visible {
    outline: 2px solid var(--main-300);
    outline-offset: 2px;
  }

  &.is-selected {
    border-color: var(--main-color);
    background: var(--main-40);
    box-shadow: 0 0 0 1px var(--main-100);
  }
}

.tr-alt-head {
  display: flex;
  align-items: baseline;
  gap: 7px;
  min-width: 0;
}

.tr-alt-title {
  overflow: hidden;
  color: var(--color-text);
  font-size: 12px;
  font-weight: 560;
  line-height: 1.45;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tr-more {
  display: flex;
  width: 100%;
  align-items: center;
  gap: 7px;
  min-height: 38px;
  margin-top: 9px;
  padding: 8px 11px;
  border: 1px dashed var(--gray-300);
  border-radius: 9px;
  background: var(--gray-25);
  color: var(--color-text-secondary);
  font-size: var(--type-caption-size);
  text-align: left;
  transition:
    border-color 0.16s ease,
    background-color 0.16s ease;

  &:hover {
    border-color: var(--main-300);
    background: var(--main-40);
    color: var(--main-700);
  }

  &:disabled {
    cursor: default;
    opacity: 0.6;
  }

  > svg {
    transition: transform 0.16s ease;

    &.is-rotated {
      transform: rotate(180deg);
    }

    &:last-child {
      margin-left: auto;
    }
  }
}

.tr-more-list {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 4px;
  margin-top: 6px;
  padding: 7px;
  border: 1px solid var(--gray-200);
  border-radius: 9px;
  background: var(--gray-25);
}

.tr-more-tip {
  grid-column: 1 / -1;
  margin: 0 2px 3px;
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
  line-height: 1.4;
}

.tr-more-item {
  display: flex;
  width: 100%;
  align-items: center;
  gap: 7px;
  padding: 6px 7px;
  border: 1px solid transparent;
  border-radius: 6px;
  background: transparent;
  color: var(--color-text);
  text-align: left;
  transition:
    border-color 0.16s ease,
    background-color 0.16s ease;

  &:hover {
    border-color: var(--main-200);
    background: var(--main-40);
  }

  &.is-selected {
    border-color: var(--main-300);
    background: var(--main-40);
  }
}

.tr-more-item-no {
  flex: 0 0 auto;
  color: var(--main-700);
  font-size: var(--type-caption-size);
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.tr-more-item-title {
  overflow: hidden;
  flex: 1;
  font-size: var(--type-caption-size);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tr-more-item-action {
  flex: 0 0 auto;
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
}

.tr-more-label {
  flex: 0 0 auto;
  font-weight: 600;
}

.tr-more-hint {
  overflow: hidden;
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tr-custom {
  display: flex;
  flex-direction: column;
  gap: 5px;
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px dashed var(--gray-200);

  input {
    width: 100%;
    height: 32px;
    padding: 0 9px;
    border: 1px solid var(--gray-200);
    border-radius: 7px;
    outline: none;
    background: var(--gray-0);
    color: var(--color-text);
    font-size: 11px;
    transition:
      border-color 0.16s ease,
      box-shadow 0.16s ease;

    &::placeholder {
      color: var(--color-text-tertiary);
    }

    &:focus {
      border-color: var(--main-color);
      box-shadow: 0 0 0 2px var(--main-50);
    }
  }
}

.tr-custom-label {
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
}

.tr-workbench {
  display: grid;
  min-height: 0;
  grid-template-columns: minmax(0, 1fr) 390px;
}

.tr-main-template {
  padding: 14px 18px 16px;
  border-right: 1px solid var(--gray-100);
}

.tr-selected-section {
  display: flex;
  align-items: baseline;
  gap: 7px;
  min-width: 0;
  margin-bottom: 8px;

  .tr-sec-no {
    font-size: var(--type-section-size);
  }

  b {
    overflow: hidden;
    color: var(--color-text-secondary);
    font-size: var(--type-meta-size);
    font-weight: var(--type-weight-medium);
    text-overflow: ellipsis;
    white-space: nowrap;
  }
}

.tr-selected-count {
  margin-left: auto;
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
  white-space: nowrap;
}

.tr-template-list {
  gap: 7px;
}

.tr-tpl-card {
  position: relative;
  display: grid;
  grid-template-columns: 17px minmax(0, 1fr);
  gap: 9px;
  padding: 9px 11px;
  border: 1px solid var(--gray-200);
  border-radius: 9px;
  background: var(--gray-0);
  cursor: pointer;
  transition:
    border-color 0.16s ease,
    background-color 0.16s ease,
    box-shadow 0.16s ease;

  &:hover {
    border-color: var(--main-200);
    background: var(--gray-25);
  }

  &:focus-visible {
    outline: 2px solid var(--main-300);
    outline-offset: 2px;
  }

  &.is-selected {
    border-color: var(--main-color);
    background: linear-gradient(135deg, var(--main-40), var(--gray-0) 74%);
    box-shadow: 0 0 0 1px var(--main-100);
  }
}

.tr-tpl-head {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.tr-tpl-kind {
  display: inline-flex;
  flex: 0 0 auto;
  height: 18px;
  align-items: center;
  padding: 0 5px;
  border: 1px solid var(--gray-200);
  border-radius: 4px;
  background: var(--gray-50);
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
  font-weight: 600;
  white-space: nowrap;
}

.tr-tpl-title {
  overflow: hidden;
  color: var(--color-text);
  font-size: var(--type-meta-size);
  font-weight: var(--type-weight-medium);
  line-height: 1.45;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tr-tpl-foot {
  display: flex;
  align-items: center;
  gap: 4px;
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);

  svg {
    color: var(--main-color);
  }
}

.tr-none-card {
  position: relative;
  display: grid;
  grid-template-columns: 17px minmax(0, 1fr);
  gap: 9px;
  margin-top: 8px;
  padding: 9px 11px;
  border: 1px dashed var(--gray-300);
  border-radius: 9px;
  background: var(--gray-25);
  cursor: pointer;
  transition:
    border-color 0.16s ease,
    background-color 0.16s ease;

  &:hover {
    border-color: var(--main-200);
  }

  &:focus-visible {
    outline: 2px solid var(--main-300);
    outline-offset: 2px;
  }

  &.is-selected {
    border-color: var(--main-color);
    background: var(--main-40);
  }
}

.tr-none-body {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 3px;
}

.tr-none-title {
  color: var(--color-text-secondary);
  font-size: 11px;
  font-weight: 600;
}

.tr-none-desc {
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
  line-height: 1.5;
}

.tr-preview {
  display: flex;
  min-height: 0;
  flex-direction: column;
  gap: 10px;
  padding: 15px 17px;
  overflow-y: auto;
  background: var(--gray-25);
}

.tr-preview-kicker {
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}

.tr-preview-head {
  display: flex;
  align-items: center;
  gap: 7px;
}

.tr-preview {
  h3 {
    margin: -2px 0 0;
    color: var(--color-text);
    font-size: 16px;
    font-weight: 600;
    line-height: 1.35;
    letter-spacing: -0.01em;
  }
}

.tr-preview-meta {
  margin: -5px 0 0;
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
}

.tr-callout {
  padding: 11px 12px;
  border: 1px solid var(--gray-200);
  border-radius: 9px;
  background: var(--gray-0);

  p {
    margin: 6px 0 0;
    color: var(--color-text-secondary);
    font-size: var(--type-caption-size);
    line-height: 1.65;
  }
}

.tr-callout-title {
  display: flex;
  align-items: center;
  gap: 5px;
  color: var(--color-text);
  font-size: var(--type-caption-size);
  font-weight: 600;

  svg {
    color: var(--main-color);
  }
}

.tr-preview-block {
  display: flex;
  flex-direction: column;
  gap: 6px;

  h4 {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 8px;
    margin: 0;
    color: var(--color-text-secondary);
    font-size: var(--type-caption-size);
    font-weight: 600;

    span {
      color: var(--color-text-tertiary);
      font-size: var(--type-caption-size);
      font-weight: 400;
    }
  }
}

.tr-stage-strip {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
}

.tr-stage-chip {
  display: inline-flex;
  min-height: 22px;
  align-items: center;
  padding: 2px 6px;
  border: 1px solid var(--gray-200);
  border-radius: 5px;
  background: var(--gray-0);
  color: var(--color-text-secondary);
  font-size: var(--type-caption-size);
  line-height: 1.4;
}

.tr-stage-arrow {
  color: var(--gray-300);
}

.tr-template-full {
  max-height: 220px;
  overflow-y: auto;
  padding: 10px 11px;
  border: 1px solid var(--gray-200);
  border-radius: 8px;
  background: var(--gray-0);
  color: var(--color-text-secondary);
  font-size: var(--type-caption-size);
  line-height: 1.75;
  white-space: pre-wrap;
  word-break: break-word;
}

.tr-slot {
  display: inline-flex;
  align-items: center;
  margin: 0 1px;
  padding: 0 4px;
  border: 1px solid var(--main-200);
  border-radius: 4px;
  background: var(--main-40);
  color: var(--main-700);
  font-size: var(--type-caption-size);
  font-weight: 600;
  line-height: 1.55;
  vertical-align: baseline;
}

.tr-table-hint {
  margin: 0;
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
  line-height: 1.5;
}

.tr-chip-row {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.tr-chip {
  display: inline-flex;
  min-height: 21px;
  align-items: center;
  padding: 2px 6px;
  border: 1px solid var(--gray-200);
  border-radius: 5px;
  background: var(--gray-0);
  color: var(--color-text-secondary);
  font-size: var(--type-caption-size);
  line-height: 1.4;

  &.is-more {
    border-style: dashed;
    color: var(--color-text-tertiary);
  }
}

.tr-preview-source {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
  margin-top: auto;
  padding-top: 9px;
  border-top: 1px solid var(--gray-200);
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);

  svg {
    color: var(--main-color);
  }

  i {
    color: var(--gray-300);
    font-style: normal;
  }
}

.tr-preview-empty {
  display: grid;
  flex: 1;
  place-items: center;
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);
}

.tr-foot {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 10px 18px;
  border-top: 1px solid var(--gray-100);
  background: var(--gray-25);
}

.tr-foot-summary {
  display: flex;
  min-width: 0;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  color: var(--color-text-tertiary);
  font-size: var(--type-caption-size);

  > svg {
    color: var(--color-success-700);
  }

  b {
    overflow: hidden;
    color: var(--color-text-secondary);
    font-weight: 600;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
}

.tr-foot-hint {
  padding-left: 6px;
  border-left: 1px solid var(--gray-200);
  color: var(--color-text-tertiary);
  white-space: nowrap;
}

// 对话页回传的原因（提交失败等），独占摘要区的一行
.tr-foot-error {
  flex: 1 1 100%;
  color: var(--color-error-700);
  font-size: 11px;
  line-height: 1.5;
}

.tr-foot-actions {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 8px;
}

.tr-btn {
  display: inline-flex;
  height: 34px;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 0 13px;
  border-radius: 7px;
  font-size: 11px;
  font-weight: 500;
  white-space: nowrap;
  transition:
    background-color 0.16s ease,
    border-color 0.16s ease,
    opacity 0.16s ease;

  &:disabled {
    cursor: default;
    opacity: 0.45;
  }

  &.is-ghost {
    border: 1px solid var(--gray-200);
    background: var(--gray-0);
    color: var(--color-text-secondary);

    &:hover:not(:disabled) {
      border-color: var(--main-200);
      background: var(--main-40);
      color: var(--main-700);
    }
  }

  &.is-primary {
    border: 1px solid var(--main-color);
    background: var(--main-color);
    color: var(--gray-0);
    box-shadow: 0 2px 8px rgba(var(--main-color-rgb), 0.22);

    &:hover:not(:disabled) {
      border-color: var(--main-600);
      background: var(--main-600);
    }
  }
}

.template-recommend-enter-active,
.template-recommend-leave-active {
  transition: opacity 0.18s ease;
}

.template-recommend-enter-active .template-recommend-modal,
.template-recommend-leave-active .template-recommend-modal {
  transition:
    transform 0.18s ease,
    opacity 0.18s ease;
}

.template-recommend-enter-from,
.template-recommend-leave-to {
  opacity: 0;
}

.template-recommend-enter-from .template-recommend-modal,
.template-recommend-leave-to .template-recommend-modal {
  opacity: 0;
  transform: translateY(8px) scale(0.99);
}

@media (max-width: 920px) {
  .template-recommend-modal.is-template {
    --rail: 260px;
    width: min(100%, 1000px);

    .tr-workbench {
      grid-template-columns: minmax(0, 1fr) 330px;
    }
  }

  .tr-head-pill {
    display: none;
  }
}

@media (max-width: 760px) {
  .template-recommend-overlay {
    padding: 0;
  }

  .template-recommend-modal,
  .template-recommend-modal.is-template {
    width: 100%;
    height: 100vh;
    height: 100dvh;
    border: 0;
    border-radius: 0;
  }

  .tr-head {
    padding: 13px 15px;
  }

  .tr-head-main h2 {
    font-size: var(--type-section-size);
  }

  .tr-head-main p {
    font-size: var(--type-caption-size);
  }

  .tr-body {
    display: flex;
    flex-direction: column;
  }

  .tr-rail {
    flex: 0 0 auto;
    max-height: 122px;
    padding: 11px 14px;
    overflow: hidden;
    border-right: 0;
    border-bottom: 1px solid var(--gray-100);

    .tr-section-no {
      font-size: var(--type-section-size);
    }

    .tr-section-title {
      font-size: 12px;
    }

    .tr-report-card,
    .tr-rail-head,
    .tr-stepper,
    .tr-rail-note {
      display: none;
    }
  }

  .tr-main-section {
    flex: 1;
    padding: 13px 14px 18px;
  }

  .tr-intro {
    margin-bottom: 10px;

    h3 {
      font-size: 12px;
    }

    p {
      font-size: var(--type-caption-size);
    }
  }

  .tr-intro-aside {
    display: none;
  }

  .tr-hero {
    padding: 12px;
  }

  .tr-hero-title {
    font-size: 15px;
  }

  .tr-alt-title {
    white-space: normal;
  }

  .tr-workbench {
    display: flex;
    flex: 1;
    min-height: 0;
    flex-direction: column;
    overflow-y: auto;
  }

  .tr-main-template {
    flex: 0 0 auto;
    padding: 12px 14px 0;
    overflow: visible;
    border-right: 0;
  }

  .tr-preview {
    flex: 0 0 auto;
    padding: 14px;
    overflow: visible;
    border-top: 1px solid var(--gray-100);
  }

  .tr-preview-source {
    margin-top: 0;
  }

  .tr-foot {
    flex-wrap: wrap;
    gap: 8px;
    padding: 9px 14px;
  }

  .tr-foot-summary {
    width: 100%;
  }

  .tr-foot-hint {
    border-left: 0;
    padding-left: 0;
  }

  .tr-foot-actions {
    width: 100%;

    .tr-btn {
      flex: 1;
    }
  }
}

@media (max-width: 420px) {
  .tr-head-main p {
    display: none;
  }

  .tr-kicker {
    font-size: var(--type-caption-size);
  }

  .tr-hero-top {
    gap: 4px;
  }

  .tr-hero-order {
    display: none;
  }

  .tr-excerpt {
    -webkit-line-clamp: 4;
  }

  .tr-more-list {
    grid-template-columns: minmax(0, 1fr);
  }

  .tr-more-item-title {
    white-space: normal;
  }

  .tr-more-item-action {
    display: none;
  }

  .tr-foot-actions {
    flex-direction: column-reverse;

    .tr-btn {
      width: 100%;
    }
  }
}
</style>

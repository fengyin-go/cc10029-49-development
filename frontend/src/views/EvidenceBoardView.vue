<template>
  <section class="page evidence-page">
    <header class="page-head">
      <div>
        <h2>原课与补课取证</h2>
        <p class="page-desc">
          按日期、节次排列当天观摩记录；同一教师同名课程的不同节次单独成场。在场次下选择可采用证据，
          由观摩员发起取证，后端生成教学反馈待办并同步给签收人。
        </p>
      </div>
      <div class="page-actions">
        <label class="filter-item">
          <span>授课日期</span>
          <input v-model="dateFilter" type="date" data-testid="evidence-date" />
        </label>
        <button class="btn" type="button" data-testid="evidence-reload" @click="reload">刷新工作表</button>
      </div>
    </header>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">当天场次</span>
        <strong class="stat-value">{{ board.summary.sessionCount }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">可采用证据</span>
        <strong class="stat-value">{{ board.summary.adoptableCount }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">未完成待办</span>
        <strong class="stat-value">{{ board.summary.openTodoCount }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">冲突待办</span>
        <strong class="stat-value">{{ board.summary.conflictTodoCount }}</strong>
      </article>
    </div>

    <section v-for="day in board.days" :key="day.date" class="day-block" :data-testid="`day-${day.date}`">
      <h3 class="day-title">
        {{ day.date }}
        <span class="day-count">{{ day.sessionCount }} 场</span>
      </h3>

      <article
        v-for="session in day.sessions"
        :key="session.id"
        class="session-card"
        :data-testid="`session-${session.id}`"
        :data-session-key="session.sessionKey"
        :data-session-type="session.sessionType"
      >
        <header class="session-head">
          <div>
            <strong>{{ session['观摩节次'] }}</strong>
            <span class="session-meta">
              {{ session['教师姓名'] }} · {{ session['课程名称'] }} · {{ session['教室编号'] }}
            </span>
          </div>
          <span class="tag" :class="session.sessionType === '补课' ? 'tag-makeup' : 'tag-original'">
            {{ session.sessionType }}
          </span>
        </header>

        <p v-if="session.sessionType === '补课'" class="makeup-note" :data-testid="`makeup-reason-${session.id}`">
          补授原课 #{{ session.makeupOf }}（{{ session.originalSession?.['授课日期'] }}
          {{ session.originalSession?.['观摩节次'] }}）：{{ session.makeupReason }}
        </p>
        <p v-else class="session-sub">{{ session['亮点摘要'] }} · 评分 {{ session['评分等级'] }}</p>

        <table class="data-table evidence-table">
          <thead>
            <tr>
              <th>选用</th>
              <th>证据类型</th>
              <th>标题</th>
              <th>摘要</th>
              <th>采集人</th>
              <th>采集时间</th>
              <th>状态</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="item in session.evidence"
              :key="item.id"
              :data-testid="`evidence-${session.id}-${item.id}`"
              :data-adoptable="item.adoptable"
            >
              <td>
                <input
                  type="checkbox"
                  :value="item.id"
                  :disabled="!item.adoptable"
                  :checked="selectedEvidence[session.id]?.includes(item.id)"
                  :data-testid="`select-evidence-${session.id}-${item.id}`"
                  @change="toggleEvidence(session.id, item.id)"
                />
              </td>
              <td>{{ item.type }}</td>
              <td>{{ item.title }}</td>
              <td>
                {{ item.summary }}
                <span v-if="item.conflictNote" class="conflict-note">⚠ {{ item.conflictNote }}</span>
              </td>
              <td>{{ item.collector }}</td>
              <td>{{ item.recordedAt }}</td>
              <td>
                {{ item.status }}
                <span v-if="item.adoptedTodoId" class="adopted-tag">待办 #{{ item.adoptedTodoId }}</span>
              </td>
            </tr>
            <tr v-if="!session.evidence.length">
              <td colspan="7" class="empty-state">该场次暂无登记证据</td>
            </tr>
          </tbody>
        </table>

        <div class="session-foot">
          <span class="session-sub">
            可采用 {{ session.adoptableEvidence.length }} 条；已采用 {{ session.adoptedEvidenceIds.length }} 条
            <template v-if="session.feedbackIds.length">
              · 关联反馈 {{ session.feedbackIds.map((id) => `#${id}`).join('、') }}
            </template>
          </span>
          <div class="page-actions">
            <input
              v-model="observerNames[session.id]"
              class="inline-input"
              :data-testid="`observer-${session.id}`"
              placeholder="观摩员"
            />
            <button
              class="btn primary"
              type="button"
              :data-testid="`collect-${session.id}`"
              :disabled="!session.adoptableEvidence.some((item) => item.adoptedTodoId === null)"
              @click="collect(session)"
            >
              发起取证
            </button>
          </div>
        </div>

        <p v-if="session.activeTodo" class="todo-banner" :data-testid="`session-todo-${session.id}`">
          在教学反馈待办 #{{ session.activeTodo.id }}（{{ session.activeTodo.status }}，签收人
          {{ session.activeTodo.signer }}）下展示采用的证据：{{
            session.activeTodo.evidenceIds.map((id) => `#${id}`).join('、')
          }}
          <button class="link" type="button" @click="openTodo(session.activeTodo.id)">打开待办</button>
        </p>
      </article>
    </section>

    <p v-if="!board.days.length" class="empty-state">当天没有观摩记录</p>

    <section v-if="activeGuide" class="guide-panel" data-testid="todo-guide">
      <header class="page-head">
        <div>
          <h3>取证待办 #{{ activeGuide.todo.id }} · {{ activeGuide.todo.status }}</h3>
          <p class="page-desc">
            采用场次：{{ activeGuide.todo.session?.['教师姓名'] }} {{ activeGuide.todo.session?.['课程名称'] }}
            {{ activeGuide.todo.session?.['授课日期'] }} {{ activeGuide.todo.session?.['观摩节次'] }}；
            证据 {{ activeGuide.todo.evidenceIds.map((id) => `#${id}`).join('、') }}；
            同步给 {{ activeGuide.todo.signer }}
          </p>
        </div>
        <button class="btn ghost" type="button" @click="activeGuide = null">收起</button>
      </header>

      <div v-if="activeGuide.conflict" class="conflict-box" data-testid="todo-conflict">
        <p class="conflict-title">{{ activeGuide.conflict.summary }}</p>
        <ul>
          <li v-for="reason in activeGuide.conflict.reasons" :key="reason">{{ reason }}</li>
        </ul>
        <p class="session-sub">
          补课场次：{{ activeGuide.conflict.makeupSession?.['授课日期'] }}
          {{ activeGuide.conflict.makeupSession?.['观摩节次'] }}（#{{ activeGuide.conflict.makeupSession?.id }}）
        </p>
        <div class="page-actions">
          <button
            class="btn"
            type="button"
            data-testid="choose-original"
            :disabled="!activeGuide.canContinueWithOriginal"
            @click="choose('original')"
          >
            按原课取证继续填写
          </button>
          <button class="btn primary" type="button" data-testid="choose-makeup" @click="choose('makeup')">
            转到补课材料再提交
          </button>
        </div>
        <p v-if="activeGuide.mustSwitchToMakeup" class="conflict-note" data-testid="todo-guidance">
          {{ activeGuide.message }}
        </p>
      </div>
      <p v-else class="session-sub" data-testid="todo-guidance">{{ activeGuide.message }}</p>

      <div class="page-actions">
        <input
          v-model="completer"
          class="inline-input"
          data-testid="todo-completer"
          placeholder="完成取证的观摩员"
        />
        <button
          class="btn primary"
          type="button"
          data-testid="todo-complete"
          :disabled="activeGuide.todo.status === '已完成'"
          @click="complete"
        >
          本人完成取证
        </button>
        <span class="session-sub">同一待办只允许一位人员完成取证</span>
      </div>
    </section>

    <footer class="page-foot">
      <span>共 {{ board.summary.sessionCount }} 场观摩、{{ board.summary.evidenceCount }} 条证据</span>
      <span v-if="notice" class="error-text" data-testid="evidence-notice">{{ notice }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref, watch } from 'vue'

import {
  chooseEvidence,
  collectEvidence,
  completeEvidenceTodo,
  loadEvidenceBoard,
  openEvidenceTodo,
  type EvidenceBoard,
  type EvidenceSession,
  type OpenTodoResult,
} from '@/api/evidence-service'

const emptyBoard: EvidenceBoard = {
  date: null,
  days: [],
  summary: {
    sessionCount: 0,
    evidenceCount: 0,
    adoptableCount: 0,
    openTodoCount: 0,
    conflictTodoCount: 0,
  },
  todos: [],
}

const board = ref<EvidenceBoard>(emptyBoard)
const dateFilter = ref('')
const notice = ref('')
const selectedEvidence = reactive<Record<number, number[]>>({})
const observerNames = reactive<Record<number, string>>({})
const activeGuide = ref<OpenTodoResult | null>(null)
const completer = ref('')

function toggleEvidence(sessionId: number, evidenceId: number) {
  const current = selectedEvidence[sessionId] ?? []
  selectedEvidence[sessionId] = current.includes(evidenceId)
    ? current.filter((id) => id !== evidenceId)
    : [...current, evidenceId]
}

async function reload() {
  notice.value = ''
  try {
    board.value = await loadEvidenceBoard(dateFilter.value)
    for (const day of board.value.days) {
      for (const session of day.sessions) {
        if (!selectedEvidence[session.id]) {
          selectedEvidence[session.id] = session.adoptableEvidence
            .filter((item) => item.adoptedTodoId === null)
            .map((item) => item.id)
        }
        if (!observerNames[session.id]) observerNames[session.id] = session['观摩人员'] || ''
      }
    }
  } catch (error) {
    notice.value = error instanceof Error ? error.message : '取证工作表读取失败'
  }
}

async function collect(session: EvidenceSession) {
  notice.value = ''
  try {
    const ids = selectedEvidence[session.id] ?? []
    const result = await collectEvidence(session.id, ids, observerNames[session.id] ?? '')
    notice.value = result.message ?? `已为场次 #${session.id} 生成取证待办`
    await reload()
    if (result.todo) await openTodo(Number(result.todo.id))
  } catch (error) {
    notice.value = error instanceof Error ? error.message : '发起取证失败'
  }
}

async function openTodo(todoId: number) {
  notice.value = ''
  try {
    const actor = completer.value || '教研室主任'
    activeGuide.value = await openEvidenceTodo(todoId, actor)
  } catch (error) {
    notice.value = error instanceof Error ? error.message : '打开待办失败'
  }
}

async function choose(choice: 'original' | 'makeup') {
  if (!activeGuide.value) return
  notice.value = ''
  try {
    const actor = completer.value || activeGuide.value.todo.signer
    const result = await chooseEvidence(activeGuide.value.todo.id, choice, actor)
    notice.value = result.message
    await reload()
    activeGuide.value = await openEvidenceTodo(activeGuide.value.todo.id, actor)
  } catch (error) {
    notice.value = error instanceof Error ? error.message : '处理取证冲突失败'
  }
}

async function complete() {
  if (!activeGuide.value) return
  notice.value = ''
  try {
    const result = await completeEvidenceTodo(activeGuide.value.todo.id, completer.value)
    notice.value = result.message
    await reload()
    activeGuide.value = null
  } catch (error) {
    notice.value = error instanceof Error ? error.message : '完成取证失败'
  }
}

watch(dateFilter, reload)
onMounted(reload)
</script>

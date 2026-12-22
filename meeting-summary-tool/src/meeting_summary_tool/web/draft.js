// 편집본마다 저장 요청을 직렬화한다. 전송 중 생긴 변경은 다음 수정 번호로 보낸다.
export class Draft {
  constructor(record, { write, label, onSaved, onConflict, onError }) {
    this.record = record;
    this.write = write;
    this.label = label;
    this.onSaved = onSaved;
    this.onConflict = onConflict;
    this.onError = onError;
    this.version = 0;
    this.dirty = false;
    this.blocked = false;
    this.closed = false;
    this.pending = null;
  }

  changed() {
    if (this.closed || this.record.archived) return;
    this.version++;
    this.dirty = true;
    this.cancelTimer();
    if (this.blocked) return;
    this.label("변경됨");
    if (!this.pending) {
      this.timer = setTimeout(() => {
        this.flush().catch((e) => {
          if (!this.closed) this.onError(e);
        });
      }, 850);
    }
  }

  cancelTimer() {
    clearTimeout(this.timer);
    this.timer = null;
  }

  close() {
    this.cancelTimer();
    this.closed = true;
  }

  async flush() {
    this.cancelTimer();
    if (this.closed || !this.dirty) return;
    if (this.blocked)
      throw Error("현재 편집본을 JSON으로 백업한 뒤 다시 여세요.");
    if (this.pending) return this.pending;
    this.pending = this.writeChanges();
    try {
      await this.pending;
    } finally {
      this.pending = null;
    }
  }

  async writeChanges() {
    while (this.dirty && !this.closed) {
      const at = this.version;
      const { id, rev, doc } = this.record;
      this.label("저장 중…");
      let response;
      try {
        // API는 전송 전에 문서를 동기적으로 JSON으로 변환한다.
        response = await this.write({ id, rev, doc });
        if (this.closed) return;
        if (response?.id !== id || response.rev !== rev + 1)
          throw Error(
            "저장 결과를 확인하지 못했습니다. 현재 편집본을 백업하세요.",
          );
      } catch (e) {
        if (this.closed) return;
        if (e.code === 409 || e.code === 404) {
          this.blocked = true;
          this.onConflict();
        }
        this.label("저장 안 됨", true);
        throw e;
      }
      this.record.rev = response.rev;
      if (at !== this.version) continue;
      this.dirty = false;
      this.label("저장됨");
      this.onSaved(this.record);
    }
  }
}

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QSplitter,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.config import get_config
from app.models import Proposal
from app.services.input_parser import parse_excel, parse_text
from app.services.schema_agent import generate_proposal
from app.services.dataverse_client import DataverseAuth, DataverseClient
from app.services.chat_agent import chat_about_proposal
from app.services.proposal_validator import validate_and_enrich_relationships
from app.services.dataverse_tool_agent import create_in_dataverse_via_agent
from app.ui.async_worker import AsyncRunner


@dataclass
class SessionState:
    proposal: Proposal | None = None
    last_input_text: str = ""
    chat: list[tuple[str, str]] = None  # (role, content)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("BA Assistant – Dataverse")
        self.resize(1100, 720)

        self.config = get_config()
        self.state = SessionState(chat=[])
        self.runner = AsyncRunner()

        self.progress = QProgressDialog("", None, 0, 0, self)
        self.progress.setWindowTitle("Working")
        self.progress.setCancelButtonText("Hide")
        self.progress.setWindowModality(Qt.WindowModal)
        self.progress.setMinimumDuration(0)
        self.progress.setAutoClose(True)
        self.progress.setAutoReset(True)
        self.progress.canceled.connect(self.progress.hide)
        self.progress.close()

        root = QWidget()
        layout = QHBoxLayout(root)

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self._build_left_panel())
        splitter.addWidget(self._build_right_panel())
        splitter.setSizes([520, 580])

        layout.addWidget(splitter)
        self.setCentralWidget(root)

    def _build_left_panel(self) -> QWidget:
        w = QWidget()
        l = QVBoxLayout(w)
        l.setContentsMargins(16, 16, 16, 16)
        l.setSpacing(10)

        title = QLabel("Input")
        title.setStyleSheet("font-size: 18px; font-weight: 600;")
        l.addWidget(title)

        btn_row = QHBoxLayout()
        self.btn_excel = QPushButton("Choose Excel")
        self.btn_excel.clicked.connect(self._on_choose_excel)
        btn_row.addWidget(self.btn_excel)

        self.btn_use_text = QPushButton("Use Text")
        self.btn_use_text.clicked.connect(self._on_use_text)
        btn_row.addWidget(self.btn_use_text)
        btn_row.addStretch(1)
        l.addLayout(btn_row)

        self.input_text = QPlainTextEdit()
        self.input_text.setPlaceholderText("Paste table/field details here…")
        self.input_text.setMinimumHeight(240)
        l.addWidget(self.input_text)

        cfg_title = QLabel("Configuration")
        cfg_title.setStyleSheet("font-size: 18px; font-weight: 600; margin-top: 6px;")
        l.addWidget(cfg_title)

        self.solution_id = QLineEdit(self.config.default_solution_id or "")
        self.solution_id.setPlaceholderText("solution id / unique name (optional)")
        l.addWidget(self._row("Solution ID", self.solution_id))

        self.openai_key = QLineEdit(self.config.openai_api_key or "")
        self.openai_key.setPlaceholderText("OpenAI API key")
        self.openai_key.setEchoMode(QLineEdit.Password)
        l.addWidget(self._row("OpenAI Key", self.openai_key))

        self.environment_id = QLineEdit(self.config.default_environment_id or "")
        self.environment_id.setPlaceholderText("environment URL (e.g. https://org.crm.dynamics.com)")
        self.environment_id.setEchoMode(QLineEdit.Password)
        l.addWidget(self._row("Environment URL", self.environment_id))

        self.tenant_id = QLineEdit(self.config.default_tenant_id or "")
        self.tenant_id.setPlaceholderText("tenant (directory) id")
        self.tenant_id.setEchoMode(QLineEdit.Password)
        l.addWidget(self._row("Tenant ID", self.tenant_id))

        self.client_id = QLineEdit(self.config.default_client_id or "")
        self.client_id.setPlaceholderText("client id")
        self.client_id.setEchoMode(QLineEdit.Password)
        l.addWidget(self._row("Client ID", self.client_id))

        self.secret = QLineEdit(self.config.default_client_secret or "")
        self.secret.setPlaceholderText("secret")
        self.secret.setEchoMode(QLineEdit.Password)
        l.addWidget(self._row("Secret", self.secret))

        self.btn_generate = QPushButton("Generate Overview")
        self.btn_generate.clicked.connect(self._on_generate)
        l.addWidget(self.btn_generate)

        self.btn_create = QPushButton("Approve & Create in Dataverse")
        self.btn_create.setEnabled(False)
        self.btn_create.clicked.connect(self._on_create)
        l.addWidget(self.btn_create)

        l.addStretch(1)
        return w

    def _build_right_panel(self) -> QWidget:
        w = QWidget()
        l = QVBoxLayout(w)
        l.setContentsMargins(16, 16, 16, 16)
        l.setSpacing(10)

        title = QLabel("Overview")
        title.setStyleSheet("font-size: 18px; font-weight: 600;")
        l.addWidget(title)

        self.overview = QPlainTextEdit()
        self.overview.setReadOnly(True)
        self.overview.setPlaceholderText("Agent output will appear here after generation…")
        l.addWidget(self.overview)

        chat_title = QLabel("Conversation")
        chat_title.setStyleSheet("font-size: 18px; font-weight: 600; margin-top: 8px;")
        l.addWidget(chat_title)

        self.chat_history = QPlainTextEdit()
        self.chat_history.setReadOnly(True)
        self.chat_history.setPlaceholderText("Ask questions to clarify the overview…")
        self.chat_history.setMinimumHeight(180)
        l.addWidget(self.chat_history)

        chat_row = QHBoxLayout()
        self.chat_input = QLineEdit()
        self.chat_input.setPlaceholderText("Type a message…")
        self.chat_input.returnPressed.connect(self._on_chat_send)
        chat_row.addWidget(self.chat_input)

        self.btn_chat_send = QPushButton("Send")
        self.btn_chat_send.setEnabled(False)
        self.btn_chat_send.clicked.connect(self._on_chat_send)
        chat_row.addWidget(self.btn_chat_send)

        l.addLayout(chat_row)

        return w

    def _row(self, label: str, field: QLineEdit) -> QWidget:
        w = QWidget()
        l = QHBoxLayout(w)
        l.setContentsMargins(0, 0, 0, 0)
        lab = QLabel(label)
        lab.setMinimumWidth(120)
        l.addWidget(lab)
        l.addWidget(field)
        return w

    def _on_choose_excel(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose Excel", "", "Excel Files (*.xlsx *.xls)")
        if not path:
            return
        try:
            parsed = parse_excel(path)
            self.input_text.setPlainText(parsed.raw_text)
            self._toast(f"Loaded {parsed.source_label} ✅")
        except Exception as e:
            self._error(str(e))

    def _on_use_text(self) -> None:
        parsed = parse_text(self.input_text.toPlainText())
        self.input_text.setPlainText(parsed.raw_text)
        self._toast("Using text input ✅")

    def _on_generate(self) -> None:
        input_text = self.input_text.toPlainText().strip()
        self.state.last_input_text = input_text

        openai_key = self.openai_key.text().strip() or (self.config.openai_api_key or "")
        def work() -> Proposal:
            proposal = generate_proposal(openai_api_key=openai_key, input_text=input_text)
            proposal = validate_and_enrich_relationships(proposal).proposal
            return proposal

        def on_result(proposal: Proposal) -> None:
            self.state.proposal = proposal
            self.overview.setPlainText(self._format_proposal(proposal))
            self.btn_create.setEnabled(True)
            self.btn_chat_send.setEnabled(True)
            self.state.chat = []
            self.chat_history.setPlainText("Assistant: Overview generated. Ask me anything to clarify before creation. 🙂")
            self._toast("Overview generated ✨")

        def on_error(message: str) -> None:
            self.btn_create.setEnabled(False)
            self.btn_chat_send.setEnabled(False)
            self._error(message)

        self._with_loading("Generating overview…", work=work, on_result=on_result, on_error=on_error)

    def _on_chat_send(self) -> None:
        if not self.state.proposal:
            self._error("Generate an overview first")
            return

        msg = self.chat_input.text().strip()
        if not msg:
            return

        openai_key = self.openai_key.text().strip() or (self.config.openai_api_key or "")
        self.state.chat.append(("user", msg))
        self.chat_history.appendPlainText(f"You: {msg}")
        self.chat_input.clear()

        conversation_snapshot = list(self.state.chat)
        proposal_snapshot = self.state.proposal
        source_snapshot = self.state.last_input_text

        def work() -> str:
            return chat_about_proposal(
                openai_api_key=openai_key,
                source_text=source_snapshot,
                proposal=proposal_snapshot,
                conversation=conversation_snapshot,
                user_message=msg,
            )

        def on_result(reply: str) -> None:
            self.state.chat.append(("assistant", reply))
            self.chat_history.appendPlainText(f"Assistant: {reply}")

        def on_error(message: str) -> None:
            self._error(message)

        self._with_loading("Thinking…", work=work, on_result=on_result, on_error=on_error)

    def _on_create(self) -> None:
        if not self.state.proposal:
            return
        proposal_to_create = validate_and_enrich_relationships(self.state.proposal).proposal

        auth = DataverseAuth(
            environment_id=self.environment_id.text().strip(),
            tenant_id=self.tenant_id.text().strip(),
            client_id=self.client_id.text().strip(),
            client_secret=self.secret.text().strip(),
        )
        if not auth.environment_id or not auth.tenant_id or not auth.client_id or not auth.client_secret:
            self._error("Environment URL, Tenant ID, Client ID, and Secret are required")
            return

        confirm = QMessageBox.question(
            self,
            "Approve & Create",
            "This will create tables/columns in Dataverse. Continue?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if confirm != QMessageBox.Yes:
            return

        openai_key = self.openai_key.text().strip() or (self.config.openai_api_key or "")

        def work() -> tuple[str, list[str]]:
            client = DataverseClient(auth)
            return create_in_dataverse_via_agent(
                openai_api_key=openai_key,
                dataverse_client=client,
                proposal=proposal_to_create,
            )

        def on_result(result: tuple[str, list[str]]) -> None:
            agent_summary, logs = result
            self.overview.appendPlainText("\n\n---\nAgent Summary:\n" + agent_summary)
            self.overview.appendPlainText("\n\n---\nCreation Log:\n" + "\n".join(logs))
            self._toast("Creation complete 🎉")

        def on_error(message: str) -> None:
            self._error(message)

        self._with_loading("Creating in Dataverse…", work=work, on_result=on_result, on_error=on_error)

    def _set_busy(self, busy: bool, text: str = "") -> None:
        has_proposal = self.state.proposal is not None

        self.btn_generate.setEnabled(not busy)
        self.btn_excel.setEnabled(not busy)
        self.btn_use_text.setEnabled(not busy)

        self.btn_create.setEnabled((not busy) and has_proposal)
        self.btn_chat_send.setEnabled((not busy) and has_proposal)
        self.chat_input.setEnabled((not busy) and has_proposal)

        if busy:
            self.progress.setLabelText(text)
            self.progress.show()
        else:
            self.progress.reset()
            self.progress.close()

    def _with_loading(self, label: str, *, work, on_result, on_error) -> None:
        self._set_busy(True, label)

        def finished() -> None:
            self._set_busy(False)

        self.runner.run(
            work,
            on_result=on_result,
            on_error=on_error,
            on_finished=finished,
        )

    def _format_proposal(self, proposal: Proposal) -> str:
        proposal = validate_and_enrich_relationships(proposal).proposal
        lines: list[str] = []

        if proposal.assumptions:
            lines.append("Assumptions:")
            for a in proposal.assumptions:
                lines.append(f"- {a}")
            lines.append("")

        if proposal.questions:
            lines.append("Questions:")
            for q in proposal.questions:
                lines.append(f"- {q}")
            lines.append("")

        for t in proposal.tables:
            lines.append(f"Table: {t.display_name} ({t.logical_name})")
            if t.description:
                lines.append(f"  Description: {t.description}")
            for f in t.fields:
                req = "required" if f.required else "optional"
                extra = f", max_length={f.max_length}" if f.max_length else ""
                if f.data_type.lower() == "lookup":
                    target = f.lookup_target_table or "<missing target>"
                    rel = f.relationship_schema_name or "<missing relationship schema>"
                    lines.append(
                        f"  - {f.display_name} ({f.logical_name}) : lookup -> {target} ({req}), relationship={rel}"
                    )
                else:
                    lines.append(f"  - {f.display_name} ({f.logical_name}) : {f.data_type} ({req}){extra}")
            lines.append("")

        return "\n".join(lines).strip() or "No tables proposed."

    def _toast(self, message: str) -> None:
        # Non-modal feedback (avoids blocking the UI/loading dialog lifecycle)
        self.statusBar().showMessage(message, 5000)

    def _error(self, message: str) -> None:
        QMessageBox.critical(self, "BA Assistant", message)

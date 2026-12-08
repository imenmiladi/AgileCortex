import { Component } from '@angular/core';
import {
  faUser,
  faPaperclip,
  faRightFromBracket,
  faChartPie,
  faClockRotateLeft,
  faHexagonNodes,
  faPaperPlane,
  faMagnifyingGlass
} from '@fortawesome/free-solid-svg-icons';

type ChatMessage = {
  role: 'user' | 'assistant';
  content: string;
  isError?: boolean;
};

type ChatApiResponse = {
  answer: string;
  thread_id: string;
  pending_approval: string | null;
};

@Component({
  selector: 'app-chat',
  templateUrl: './chat.component.html',
  styleUrls: ['./chat.component.css']
})
export class ChatComponent {
  // Icons
  faUser = faUser;
  faPaperclip = faPaperclip;
  faRightFromBracket = faRightFromBracket;
  faChartPie = faChartPie;
  faClockRotateLeft = faClockRotateLeft;
  faHexagonNodes = faHexagonNodes;
  faPaperPlane = faPaperPlane;
  faMagnifyingGlass = faMagnifyingGlass;

  // Component state
  recentChats: string[] = [];
  messages: ChatMessage[] = [];
  searchQuery = '';
  message = '';
  isLoading = false;
  pendingApproval: string | null = null;
  selectedModel="gpt"
  threadId: string | null = null;

  formatMessage(content: string): string {
    const escaped = content
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');

    return escaped
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/\n/g, '<br>');
  }

  async handleSendMessage(event: Event): Promise<void> {
    event.preventDefault();
    if (!this.message.trim()) {
      return;
    }

    const promptToSend = this.message;
    this.message = '';
    this.messages.push({ role: 'user', content: promptToSend });
    this.isLoading = true;

    try {
      const res = await fetch('http://localhost:8000/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: promptToSend,
          thread_id: this.threadId
        })
      });

      if (!res.ok) {
        let detail = '';
        try {
          const errorBody = await res.json();
          detail = errorBody.detail || errorBody.message || '';
        } catch {
          // La réponse d'erreur n'est pas forcément au format JSON.
        }
        throw new Error(detail || `Le serveur a répondu avec le statut ${res.status}.`);
      }

      const data: ChatApiResponse = await res.json();

      this.threadId = data.thread_id;
      this.pendingApproval = data.pending_approval;
      if (!this.pendingApproval) {
        this.messages.push({
          role: 'assistant',
          content: data.answer || 'Le serveur a renvoyé une réponse vide.'
        });
      }
      this.recentChats.push(promptToSend);

    } catch (error) {
      console.error('Erreur lors de l\'envoi du message :', error);
      const detail = error instanceof Error ? error.message : 'Erreur inconnue.';
      const message = detail === 'Failed to fetch' || detail === 'Load failed'
        ? 'Impossible de joindre le backend (http://localhost:8000). Vérifie que l’API FastAPI est démarrée.'
        : `Échec de l’envoi : ${detail}`;
      this.messages.push({ role: 'assistant', content: message, isError: true });
    } finally {
      this.isLoading = false;
    }
  }

  async respondToApproval(approved: boolean): Promise<void> {
    if (!this.threadId || !this.pendingApproval || this.isLoading) {
      return;
    }

    this.isLoading = true;
    try {
      const res = await fetch('http://localhost:8000/chat/approval', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          thread_id: this.threadId,
          approved
        })
      });

      if (!res.ok) {
        let detail = '';
        try {
          const errorBody = await res.json();
          detail = errorBody.detail || errorBody.message || '';
        } catch {
          // La réponse d'erreur n'est pas forcément au format JSON.
        }
        throw new Error(detail || `Le serveur a répondu avec le statut ${res.status}.`);
      }

      const data: ChatApiResponse = await res.json();
      this.pendingApproval = data.pending_approval;
      if (!this.pendingApproval) {
        this.messages.push({
          role: 'assistant',
          content: data.answer || 'La demande est terminée.'
        });
      }
    } catch (error) {
      console.error('Erreur lors de la validation Jira :', error);
      const detail = error instanceof Error ? error.message : 'Erreur inconnue.';
      this.messages.push({
        role: 'assistant',
        content: `Échec de la validation : ${detail}`,
        isError: true
      });
    } finally {
      this.isLoading = false;
    }
  }
}

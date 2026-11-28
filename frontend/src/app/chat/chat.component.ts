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
  searchQuery = '';
  message = '';
  response = '';
  isLoading = false;
  selectedModel="gpt"

  async handleSendMessage(event: Event): Promise<void> {
    event.preventDefault();
    if (!this.message.trim()) {
      return;
    }

    const promptToSend = this.message;
    this.message = '';
    this.response = '...';
    this.isLoading = true;

    try {
      const res = await fetch('http://localhost:8000/call', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          prompt: promptToSend,
          model: this.selectedModel
        })
      });

      if (!res.ok) {
        throw new Error('Operation failed');
      }

      this.response = await res.text();
    } catch (err) {
      console.error(err);
      this.response = 'Error sending message.';
    } finally {
      this.isLoading = false;
    }
  }

}

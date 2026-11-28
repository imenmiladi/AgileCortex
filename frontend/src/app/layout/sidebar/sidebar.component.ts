import { Component } from '@angular/core';
import { faUser, faPaperclip, faRightFromBracket, faChartPie, faClockRotateLeft, faHexagonNodes, faPaperPlane, faMagnifyingGlass } from '@fortawesome/free-solid-svg-icons';

@Component({
  selector: 'app-sidebar',
  templateUrl: './sidebar.component.html',
  styleUrls: ['./sidebar.component.css']
})
export class SidebarComponent {
    faUser = faUser;
    faPaperclip = faPaperclip;
    faRightFromBracket = faRightFromBracket;
    faChartPie = faChartPie;
    faClockRotateLeft = faClockRotateLeft;
    faHexagonNodes = faHexagonNodes;
    faPaperPlane = faPaperPlane;
    faMagnifyingGlass = faMagnifyingGlass;
    
  startNewChat(){}
}

export type Status = 'submitted'|'acknowledged'|'assigned'|'in_progress'|'resolved'|'closed'
export type Priority = 'low'|'medium'|'high'|'critical'
export type Update = { id:string; message:string; date:string }
export type Complaint = { id:string; reference:string; title:string; description:string; category:string; status:Status; priority:Priority; latitude:number; longitude:number; address:string; ward:string; department:string; assignedTo:string; createdAt:string; updates:Update[] }

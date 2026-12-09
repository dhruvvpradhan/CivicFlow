import type { Complaint } from './types'
const hoursAgo=(n:number)=>new Date(Date.now()-n*3600000).toISOString()
const rows: Array<[string,string,string,string,Complaint['status'],Complaint['priority'],number,number,string,string,string,string,number]> = [
 ['CF-2026-0001','Pothole on MG Road','Deep pothole forming beside the bus stop. Two-wheelers are swerving into traffic.','Roads','in_progress','high',12.9716,77.5946,'Mahatma Gandhi Road','Shivajinagar','Roads & Transport','Ravi Kumar',2],
 ['CF-2026-0002','Water leak on 12th Cross','A pipe has been leaking since yesterday and water is pooling across the footpath.','Water','assigned','critical',12.9751,77.6012,'12th Cross, Indiranagar','CV Raman Nagar','Water & Drainage','Meera Shah',3],
 ['CF-2026-0003','Streetlight not working','Three streetlights are out near the park entrance; the stretch is very dark at night.','Electricity','acknowledged','medium',12.9684,77.6068,'100 Feet Road, Indiranagar','CV Raman Nagar','Electricity','Arjun Nair',8],
 ['CF-2026-0004','Overflowing public bin','The public bin has been overflowing for two days and needs collection.','Sanitation','submitted','medium',12.9820,77.5900,'Commercial Street','Shivajinagar','Sanitation','',10],
 ['CF-2026-0005','Broken footpath tiles','Loose and broken tiles create a trip hazard near the clinic entrance.','Footpath','in_progress','high',12.9641,77.5852,'Residency Road','Shantinagar','Roads & Transport','Ravi Kumar',5],
 ['CF-2026-0006','Storm drain blockage','Drain is blocked with debris. Please clear it before the next rain.','Drainage','resolved','low',12.9885,77.6120,'Old Airport Road','CV Raman Nagar','Water & Drainage','Meera Shah',28],
 ['CF-2026-0007','Park bench damaged','A bench has a broken frame and exposed metal edge near the east gate.','Parks','submitted','low',12.9590,77.6003,'Cubbon Park, east gate','Shantinagar','Parks & Public Spaces','',12],
 ['CF-2026-0008','Roadside debris','Construction debris is blocking half of the service lane.','Roads','acknowledged','medium',12.9794,77.5838,'Cubbon Road','Shivajinagar','Roads & Transport','Ravi Kumar',15],
]
export const departments=['Roads & Transport','Water & Drainage','Sanitation','Electricity','Parks & Public Spaces']
export const initialComplaints: Complaint[] = rows.map(([reference,title,description,category,status,priority,latitude,longitude,address,ward,department,assignedTo,hours],i)=>({id:`case-${i+1}`,reference,title,description,category,status,priority,latitude,longitude,address,ward,department,assignedTo,createdAt:hoursAgo(hours),updates:[{id:`u-${i}`,message:'Your report has been received and added to the municipal queue.',date:hoursAgo(hours)}]}))

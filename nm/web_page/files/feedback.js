// Exact advocate disclosure. Only the explicit reviewed preview can be sent.
export function feedbackControl({entry,ask,newRequest,scope,current,Refused}) {
  const root = document.createElement("section"); root.className="feedback-control";
  const open = document.createElement("button");
  open.type = "button"; open.className = "text-button"; open.textContent = "Give feedback";
  root.append(open);
  const newField = (parent,name,text,tag) => {
    const label=document.createElement("label"), field=document.createElement(tag);
    label.append(text,field); field.name=name; parent.append(label);
    return field;
  };
  open.onclick = async () => {
    const captured=scope();
    open.disabled=true;
    try {
      const source=await ask(`/api/matters/${captured.matter}/feedback/source?entry=M${entry}`,undefined,false,undefined,captured.view);
      if (!current(captured) || !root.isConnected) return;
      const form=document.createElement("form");
      const title=document.createElement("h3"); title.textContent="Feedback to NM's owner";
      const help=document.createElement("p"); help.textContent="Keep one exact excerpt, or clear it and add a note. The owner receives only the approved preview.";
      form.append(title,help);
      const excerpt=newField(form,"selection","Selected excerpt","textarea");
      excerpt.value=source.words; excerpt.rows=5; excerpt.maxLength=12000;
      const mark=newField(form,"mark","Mark this work","select");
      for (const choice of ["helpful","wrong"]) {
        const option=document.createElement("option"); option.value=choice; option.textContent=choice==="helpful"?"Helpful":"Wrong"; mark.append(option);
      }
      const note=newField(form,"note","Your note","textarea"); note.rows=3; note.maxLength=6000;
      const preview=document.createElement("button"); preview.className="button"; preview.type="submit"; preview.textContent="Preview for owner";
      const send=document.createElement("button"); send.className="button"; send.type="button"; send.textContent="Send this feedback"; send.hidden=true;
      const status=document.createElement("p"); status.className="told"; status.setAttribute("role","status"); status.tabIndex=-1;
      const shown=document.createElement("div"); shown.className="owner-account"; shown.hidden=true;
      const cancel=document.createElement("button"); cancel.type="button"; cancel.className="text-button"; cancel.textContent="Cancel feedback";
      form.append(preview,shown,send,cancel,status); root.replaceChildren(form);
      let accepted=null, generation=0;
      function say(words) {
        status.textContent=words;
        status.focus({preventScroll:true});
        status.scrollIntoView({block:"center"});
      }
      function clear() {
        generation++; accepted=null; shown.replaceChildren(); shown.hidden=true; send.hidden=true; status.textContent="";
      }
      form.addEventListener("input",clear);
      cancel.onclick=()=>{ clear(); root.replaceChildren(open); open.disabled=false; };
      const fields=()=>({version:captured.version,view:captured.view,entry:`M${entry}`,selection:excerpt.value,mark:mark.value,note:note.value});
      form.onsubmit=async event=>{
        event.preventDefault(); clear(); const request=generation, given=fields(); preview.disabled=true;
        try {
          const found=await ask(`/api/matters/${captured.matter}/feedback/preview`,given);
          if (request!==generation || !current(captured) || !root.isConnected) return;
          accepted={given,feedback:found.feedback,digest:found.digest,operation:newRequest()};
          const heading=document.createElement("h4"); heading.textContent="Exactly what the owner will see"; shown.append(heading);
          for (const [label,words] of [["Work",found.projection.kind],["Mark",found.projection.mark],["Excerpt",found.projection.excerpt],["Note",found.projection.note]]) {
            const row=document.createElement("p"); row.textContent=label+": "+words; shown.append(row);
          }
          shown.hidden=false; send.hidden=false; status.textContent="Review this preview before sending."; shown.scrollIntoView({block:"start"});
        } catch (error) {
          if (request===generation) say(error.told ?? "The preview could not be confirmed. Retry.");
        } finally { preview.disabled=false; }
      };
      send.onclick=async()=>{
        if (!accepted || JSON.stringify(accepted.given)!==JSON.stringify(fields()) || !current(captured)) return;
        const request=generation, chosen=accepted; send.disabled=true;
        try {
          const result=await ask(`/api/matters/${captured.matter}/feedback/commit`,{...chosen.given,feedback:chosen.feedback,digest:chosen.digest,operation:chosen.operation});
          if (request!==generation || !current(captured) || !result.submitted) return;
          clear(); form.replaceChildren(status); say("Feedback sent to the owner.");
        } catch (error) {
          if (request===generation) {
            if (error instanceof Refused) { clear(); }
            say(error.told ?? "Could not confirm sending. Retry this same feedback.");
          }
        } finally { send.disabled=false; }
      };
    } catch (error) { open.disabled=false; open.textContent=error.told ?? "Retry feedback"; }
  };
  return root;
}

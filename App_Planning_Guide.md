# App Planning Guide

*A flexible set of strategies to help you collaborate with AI and think like a developer.*

**Google — AI Professional Certificate**

---

## 1. Find a problem that you can solve with an app

Start with a task you do often that's slow, repetitive, or easy to get wrong.

A good sign your task could be an app: You do the same process again and again, and the output has to follow the same rules every time.

Use AI as a brainstorm partner to turn this problem into an app idea.

---

## 2. Describe your app in four parts

Open a new chat and enter your first prompt with the following information:

```mermaid
flowchart TD
    A["**Input**<br/>what you give the model<br/><i>e.g. your meeting notes</i>"]
    B["**Process**<br/>what it does with the input<br/><i>e.g. sorts them into action items and owners</i>"]
    C["**Output**<br/>what it produces<br/><i>e.g. a clean task checklist</i>"]
    D["**Goal**<br/>what that helps you do<br/><i>e.g. leave every meeting with a clear to-do list</i>"]

    A --> B --> C --> D
```

Together, the four parts form your first prompt to plan your app:

> I want to build an app that takes [input] and does [process] to create [output]. This will help me [goal]. Help me plan it out before we build anything.

---

## 3. Shape your plan

Put the model to work as a thought partner. Each *move* below is a technique for improving your plan. Use the ones your app needs, in any order.

- **Upload a document for context:** Do this when the plan is missing the specifics of your task. Check your organization's policy before uploading sensitive data.
- **Let the model interview you:** Have it ask you questions to create the plan. Its questions uncover project requirements you wouldn't think to mention on your own. Answer at least three.
- **Strengthen your plan:** Ask the model for weak spots, then turn each one into a rule the app has to follow.
- **Cut what you don't need:** Tell the model to remove anything that doesn't serve your goal, like a feature you won't use.

> ✅ **Remember:** The model improves the plan, but you decide what stays in.

---

## 4. Prepare and review your final plan

- **Pull it together:** Ask the model to combine your whole planning conversation into one clear prompt it can build the app from.
- **Review it:** Check the prompt against your goal for anything missing, unclear, or contradictory.

---

## 5. Build your prototype and try it

- Use your app-building tool to turn your final plan into a working prototype.
- Expect a working first version, not a finished product. Some features may not work yet.
- Test it with a real task from your own work. Note anything that doesn't work the way you need. That list is where debugging starts.

---

*Google*

import { SubmissionItem, StatsData } from "../types";

const ONE_DAY = 24 * 3600 * 1000;
function formatDateKey(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function recalculateStats(history: SubmissionItem[]): StatsData {
  const solvedTitles = new Set<string>();
  const diffCount = { Easy: 0, Medium: 0, Hard: 0 };
  const catCount: Record<string, number> = {};
  const langCount: Record<string, number> = {};
  const dailyActivity: Record<string, number> = {};

  for (const item of history) {
    if (!solvedTitles.has(item.title)) {
      solvedTitles.add(item.title);
      diffCount[item.difficulty] = (diffCount[item.difficulty] || 0) + 1;
      catCount[item.category] = (catCount[item.category] || 0) + 1;
    }
    langCount[item.language] = (langCount[item.language] || 0) + 1;

    if (item.synced_at) {
      const d = new Date(item.synced_at);
      const key = formatDateKey(d);
      dailyActivity[key] = (dailyActivity[key] || 0) + 1;
    }
  }

  // Calculate streaks
  const datesSorted = Object.keys(dailyActivity).sort();
  let currentStreak = 0;
  let longestStreak = 0;

  if (datesSorted.length > 0) {
    const todayKey = formatDateKey(new Date());
    const yesterday = new Date(Date.now() - ONE_DAY);
    const yesterdayKey = formatDateKey(yesterday);

    // check if current streak is active (solved today or yesterday)
    let checkDate = dailyActivity[todayKey] ? new Date() : dailyActivity[yesterdayKey] ? yesterday : null;

    if (checkDate) {
      while (true) {
        const key = formatDateKey(checkDate);
        if (dailyActivity[key]) {
          currentStreak++;
          checkDate = new Date(checkDate.getTime() - ONE_DAY);
        } else {
          break;
        }
      }
    }

    // Longest streak
    let tempStreak = 0;
    let prevTimestamp = 0;
    for (const dateStr of datesSorted) {
      const ts = new Date(dateStr).getTime();
      if (prevTimestamp === 0) {
        tempStreak = 1;
      } else {
        const diffDays = Math.round((ts - prevTimestamp) / ONE_DAY);
        if (diffDays === 1) {
          tempStreak++;
        } else if (diffDays > 1) {
          tempStreak = 1;
        }
      }
      prevTimestamp = ts;
      if (tempStreak > longestStreak) {
        longestStreak = tempStreak;
      }
    }
  }

  return {
    total: solvedTitles.size,
    difficulty: diffCount,
    categories: catCount,
    languages: langCount,
    solved_titles: Array.from(solvedTitles),
    history,
    streak: {
      currentStreak,
      longestStreak: Math.max(longestStreak, currentStreak),
      lastSolvedDate: datesSorted[datesSorted.length - 1] || "",
    },
    dailyActivity,
  };
}


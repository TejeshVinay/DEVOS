import { cap } from '../models/lookup';

/** A skill or a temporary role a person took for THIS meeting. It is a label on the person, never a kind of person: the same developer may take another skill in the next meeting. */
export function SkillBadge({ skill, role }: { skill?: string | null; role?: string | null }) {
  if (!skill && !role) return null;
  return (
    <span className="flex flex-wrap items-center gap-1">
      {skill && (
        <span data-testid="skill-badge" title="Skill taken for this meeting" className="rounded-[3px] border border-[#555555]/30 bg-[#555555]/10 px-1.5 py-0.5 text-[10px] font-semibold text-[#444444]">
          {cap(skill)}
        </span>
      )}
      {role && (
        <span data-testid="role-badge" title="Temporary role in this meeting" className="rounded-[3px] border border-[#444444]/30 bg-[#444444]/10 px-1.5 py-0.5 text-[10px] font-medium italic text-[#444444]">
          {role}
        </span>
      )}
    </span>
  );
}

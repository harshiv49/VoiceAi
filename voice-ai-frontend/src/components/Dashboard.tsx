import StatsCard from "./StatsCard";
import PendingTable from "./PendingTable";

export default function Dashboard() {
  const stats = [
    {
      title: "Total Requests",
      value: "1,234",
      icon: "💬",
      trend: "+12.5%",
      trendUp: true,
    },

    {
      title: "Avg Response Time",
      value: "1.2s",
      icon: "⚡",
      trend: "-5.3%",
      trendUp: true,
    },
    {
      title: "Success Rate",
      value: "98.5%",
      icon: "✅",
      trend: "+2.1%",
      trendUp: true,
    },
  ];

  return (
    <div className="p-8">
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
        {stats.map((stat) => (
          <StatsCard key={stat.title} {...stat} />
        ))}
      </div>

      <div className="mt-6">
        <PendingTable />
      </div>
    </div>
  );
}

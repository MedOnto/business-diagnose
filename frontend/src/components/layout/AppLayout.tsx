import { memo, Suspense, useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { motion, useReducedMotion } from 'framer-motion';
import { Header } from './Header';
import { Sidebar } from './Sidebar';
import { Breadcrumbs } from './PageHeader';
import { PageSkeleton } from '@/components/Skeleton';
import { CommandPalette } from '@/components/CommandPalette';

function AppLayoutImpl() {
  const { pathname } = useLocation();
  const reduced = useReducedMotion();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [commandsOpen, setCommandsOpen] = useState(false);
  return (
    <div className="flex h-dvh flex-col overflow-hidden bg-canvas">
      <Header onSearch={() => setCommandsOpen(true)} onMobileNav={() => setMobileNavOpen(true)} />
      <div className="flex min-h-0 flex-1">
        <Sidebar mobileOpen={mobileNavOpen} setMobileOpen={setMobileNavOpen} />
        <main id="main-content" className="min-w-0 flex-1 overflow-auto">
          <div className="mx-auto max-w-[1440px] px-4 py-5 sm:px-6 lg:px-8">
            <Breadcrumbs />
            <Suspense fallback={<PageSkeleton />}>
              <motion.div
                key={pathname}
                initial={reduced ? false : { opacity: 0, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: reduced ? 0 : 0.16 }}
              >
                <Outlet />
              </motion.div>
            </Suspense>
          </div>
        </main>
      </div>
      <CommandPalette open={commandsOpen} onOpenChange={setCommandsOpen} />
    </div>
  );
}

export default memo(AppLayoutImpl);

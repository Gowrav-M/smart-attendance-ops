"use client";

import React from "react";
import { ChevronDown, Wrench } from "lucide-react";

export interface IconProps extends React.SVGProps<SVGSVGElement> {
  size?: number;
  className?: string;
}

export function HugeiconsIcon({
  icon: Icon,
  size = 18,
  className = "",
  ...props
}: {
  icon: React.ComponentType<IconProps>;
  size?: number;
  className?: string;
} & React.SVGProps<SVGSVGElement>) {
  if (!Icon) return null;
  return <Icon size={size} className={className} {...props} />;
}

export const ArrowDown01Icon: React.FC<IconProps> = ({ size = 18, className = "", ...props }) => {
  return <ChevronDown size={size} className={className} {...props} />;
};

export const ToolsIcon: React.FC<IconProps> = ({ size = 18, className = "", ...props }) => {
  return <Wrench size={size} className={className} {...props} />;
};
